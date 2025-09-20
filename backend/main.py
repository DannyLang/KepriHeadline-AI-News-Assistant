from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from typing import List, Optional
import google.generativeai as genai
from scraper import scrape_news, KepriNewsAI
import os
import logging
from dotenv import load_dotenv
import asyncio
from slowapi import Limiter
from slowapi.util import get_remote_address
from slowapi.middleware import SlowAPIMiddleware

# Initialize environment
load_dotenv()

# Debug: Check if .env is loaded
print("Environment variables loaded:")
print(f"GEMINI_API_KEY exists: {'GEMINI_API_KEY' in os.environ}")
print(f"NEWS_SOURCE_URL: {os.getenv('NEWS_SOURCE_URL')}")

# Configure Gemini client
genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel('gemini-1.5-flash')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI()

# Rate limiting (5 requests/minute per IP)
limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)

# Allow WordPress admin and frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://your-wordpress-site.com",  # Frontend
        "http://localhost:8000"             # Local testing
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"]
)

# ✅ Gemini client configured
logger.info("Gemini client configured successfully")

class ChatRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=500, description="User's question about news")
    user_id: Optional[str] = Field(None, description="Optional user identifier for tracking")

class ChatResponse(BaseModel):
    reply: str
    sources: List[str]

class HealthResponse(BaseModel):
    status: str
    model: str
    rate_limit: str

# New models for recommendation system
class NewsTabsRequest(BaseModel):
    user_query: Optional[str] = Field(None, description="User query for personalized recommendations")
    user_preferences: Optional[dict] = Field(None, description="User preferences for topics and locations")

class NewsTabsResponse(BaseModel):
    status: str
    topic_tabs: dict
    regional_tabs: dict
    total_articles: int
    last_updated: Optional[str]

class ArticleRecommendationRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=200, description="Search query for articles")
    max_results: Optional[int] = Field(10, ge=1, le=50, description="Maximum number of results")
    user_preferences: Optional[dict] = Field(None, description="User preferences")

class ArticleRecommendationResponse(BaseModel):
    status: str
    query: str
    articles: List[dict]
    total_found: int
    showing: int

class ArticleDetailsRequest(BaseModel):
    article_id: str = Field(..., description="Article ID to get details for")

class ArticleDetailsResponse(BaseModel):
    status: str
    article: Optional[dict] = None
    error: Optional[str] = None

class ArticleSearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=200, description="Search query")
    filters: Optional[dict] = Field(None, description="Search filters")
    max_results: Optional[int] = Field(20, ge=1, le=100, description="Maximum results")

class ArticleSearchResponse(BaseModel):
    status: str
    query: str
    filters: dict
    articles: List[dict]
    total_found: int
    showing: int

def _check_gratitude(question: str) -> str | None:
    """
    Check if user is expressing gratitude, greetings, or farewells and return appropriate response
    """
    question_lower = question.lower().strip()
    
    # Indonesian gratitude keywords
    gratitude_keywords = [
        'terima kasih', 'terimakasih', 'thanks', 'thank you', 'makasih',
        'sangat membantu', 'sangat berguna', 'bagus sekali', 'keren',
        'mantap', 'top', 'excellent', 'great', 'awesome', 'wonderful',
        'sempurna', 'perfect', 'luar biasa', 'hebat', 'bagus banget',
        'sangat informatif', 'sangat bermanfaat', 'berguna banget',
        'appreciate', 'appreciated', 'grateful', 'bersyukur'
    ]
    
    # Greeting keywords
    greeting_keywords = [
        'halo', 'hai', 'hi', 'hello', 'selamat pagi', 'selamat siang',
        'selamat sore', 'selamat malam', 'assalamualaikum', 'salam'
    ]
    
    # Farewell keywords
    farewell_keywords = [
        'bye', 'goodbye', 'sampai jumpa', 'dadah', 'selamat tinggal',
        'see you', 'sampai nanti', 'sampai ketemu lagi'
    ]
    
    # Check for gratitude expressions
    for keyword in gratitude_keywords:
        if keyword in question_lower:
            gratitude_responses = [
                "Terima kasih banyak! 😊 Senang bisa membantu Anda mendapatkan informasi terbaru tentang Kepri. Jangan ragu untuk bertanya lagi ya!",
                "Sama-sama! 😄 Senang sekali bisa memberikan informasi yang berguna. Ada yang ingin ditanyakan lagi tentang berita Kepri?",
                "Terima kasih atas apresiasinya! 🙏 Saya selalu siap membantu Anda dengan berita terbaru dari Kepri. Silakan tanya lagi kapan saja!",
                "Alhamdulillah bisa membantu! 😊 Terima kasih sudah menggunakan layanan berita Kepri. Ada pertanyaan lain yang bisa saya bantu?",
                "Terima kasih! 😊 Senang sekali informasi yang saya berikan bermanfaat. Jangan sungkan untuk bertanya lagi tentang berita Kepri ya!"
            ]
            import random
            return random.choice(gratitude_responses)
    
    # Check for greetings
    for keyword in greeting_keywords:
        if keyword in question_lower:
            greeting_responses = [
                "Halo! 😊 Selamat datang di Kepri News Chatbot! Saya siap membantu Anda dengan berita terbaru dari Kepri. Ada yang ingin ditanyakan?",
                "Hai! 👋 Senang bertemu dengan Anda! Saya adalah asisten berita Kepri yang siap memberikan informasi terbaru. Apa yang ingin Anda ketahui?",
                "Assalamualaikum! 😊 Selamat datang! Saya siap membantu Anda dengan berita terkini dari Kepri. Silakan tanyakan apa saja!",
                "Hello! 😄 Selamat datang di layanan berita Kepri! Saya bisa membantu Anda dengan informasi terbaru. Ada pertanyaan?"
            ]
            import random
            return random.choice(greeting_responses)
    
    # Check for farewells
    for keyword in farewell_keywords:
        if keyword in question_lower:
            farewell_responses = [
                "Sampai jumpa! 😊 Terima kasih sudah menggunakan Kepri News Chatbot. Jangan ragu untuk kembali lagi ya!",
                "Dadah! 👋 Senang bisa membantu Anda hari ini. Sampai ketemu lagi untuk berita terbaru Kepri!",
                "Selamat tinggal! 😄 Terima kasih sudah berkunjung. Sampai jumpa lagi untuk update berita Kepri!",
                "Bye bye! 😊 Semoga informasi yang saya berikan bermanfaat. Sampai nanti!"
            ]
            import random
            return random.choice(farewell_responses)
    
    return None

@app.post("/chat", response_model=ChatResponse)
@limiter.limit("5/minute")
async def chat(request: Request, chat_request: ChatRequest):
    """Handle news Q&A with Groq"""
    try:
        logger.info(f"Received chat request: {chat_request.question}")
        
        # 1. Get fresh news content
        logger.info("Fetching news...")
        try:
            # Force fresh scraping by using KepriNewsAI directly
            # This bypasses any potential caching issues
            scraper = KepriNewsAI()
            news = await asyncio.to_thread(scraper.scrape_comprehensive_news, days_back=7)
            logger.info(f"News scraping result - Status: {news.get('status')}")
            logger.info(f"Headlines: {len(news.get('headlines', []))}, Articles: {len(news.get('articles', []))}")
            logger.info(f"Days searched: {news.get('days_searched', 'unknown')}")
            
            # Debug: Show article dates
            if news.get('articles'):
                logger.info("Article dates found:")
                for i, article in enumerate(news['articles'][:3]):
                    timestamp = article.get('timestamp', 'No timestamp')
                    headline = article.get('headline', 'No headline')[:50]
                    logger.info(f"  {i+1}. {headline}... - {timestamp}")
            
            if not news.get("articles"):
                logger.error("No articles found in news data")
                logger.error(f"News data keys: {list(news.keys()) if news else 'None'}")
                if news.get('error'):
                    logger.error(f"Scraper error: {news['error']}")
                raise HTTPException(status_code=503, detail="News content unavailable")
                
        except Exception as scrape_error:
            logger.error(f"News scraping failed: {str(scrape_error)}")
            raise HTTPException(status_code=503, detail=f"News scraping failed: {str(scrape_error)}")

        # 2. Fast pre-filtering by date and region based on the user query
        def _parse_date_safely(ts: str):
            try:
                # try common formats
                for fmt in ["%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y"]:
                    try:
                        return __import__('datetime').datetime.strptime(ts.split()[0], fmt)
                    except:
                        continue
            except:
                return None
            return None

        def _only_date(dt):
            return dt.date() if dt else None

        q = chat_request.question.lower()
        today = __import__('datetime').datetime.now().date()
        yesterday = today - __import__('datetime').timedelta(days=1)

        # Detect region keywords (karimun, batam, bintan, lingga, natuna, anambas, kepri)
        region_map = {
            'karimun': ['karimun'],
            'batam': ['batam'],
            'bintan': ['bintan','tanjungpinang','tanjung pinang'],
            'lingga': ['lingga'],
            'natuna': ['natuna'],
            'anambas': ['anambas'],
            'kepri': ['kepri','kepulauan riau','riau islands','provinsi kepri']
        }
        selected_region_keywords = None
        for region, keys in region_map.items():
            if region in q:
                selected_region_keywords = keys
                break

        # Build filtered list
        filtered_articles = []
        for art in news.get('articles', []):
            ts = art.get('timestamp', '')
            dt = _parse_date_safely(ts)
            d = _only_date(dt)

            # date filters
            pass_date = True
            if 'kemarin' in q:
                pass_date = (d == yesterday)
            elif 'hari ini' in q:
                pass_date = (d == today)
            elif '7 hari' in q or 'tujuh hari' in q or 'minggu ini' in q:
                # already limited to 7 days by scraper; keep as is
                pass

            # region filters
            pass_region = True
            if selected_region_keywords:
                text = (art.get('headline','') + ' ' + art.get('text','') + ' ' + art.get('url','')).lower()
                pass_region = any(k in text for k in selected_region_keywords)

            if pass_date and pass_region:
                filtered_articles.append(art)

        # If strict filter yields nothing for kemarin/hari ini, keep closest recent items from that region (fallback)
        if not filtered_articles and (('kemarin' in q) or ('hari ini' in q)):
            if selected_region_keywords:
                for art in news.get('articles', []):
                    text = (art.get('headline','') + ' ' + art.get('text','') + ' ' + art.get('url','')).lower()
                    if any(k in text for k in selected_region_keywords):
                        filtered_articles.append(art)
            else:
                filtered_articles = news.get('articles', [])

        # Build minimal, fast context (headlines + date only)
        def _fmt_row(idx, a):
            return f"{idx}. [{a.get('timestamp','-')}] {a.get('headline','-')}"

        limited = filtered_articles[:3] if filtered_articles else news.get('articles', [])[:3]
        news_context = "Berita (terfilter permintaan):\n\n" + "\n".join(_fmt_row(i+1, a) for i,a in enumerate(limited)) + "\n"
        
        logger.info(f"Prepared news context: {len(news_context)} characters")

        # 3. Check if user is expressing gratitude
        gratitude_response = _check_gratitude(chat_request.question)
        if gratitude_response:
            logger.info("User expressing gratitude, returning gratitude response")
            return ChatResponse(
                reply=gratitude_response,
                sources=["Terima kasih atas apresiasi Anda!"]
            )
        
        # 4. Check if this is a date-specific query
        query_lower = chat_request.question.lower()
        is_date_query = any(phrase in query_lower for phrase in [
            'tanggal berapa', 'kapan', 'kapan berita', 'tanggal', 'hari apa',
            'kapan terjadi', 'tanggal berita', 'kapan dipublikasi', 'kapan dirilis'
        ])

        # 5. Generate AI response using Gemini
        logger.info("Calling Gemini API...")
        
        try:
            # Create the enhanced prompt for Gemini
            if is_date_query or ('kemarin' in query_lower) or ('hari ini' in query_lower):
                prompt = f"""Kamu adalah asisten berita untuk Kepri Headline yang ahli dalam memberikan rangkuman berita yang relevan berdasarkan tanggal dengan akurat.

Aturan khusus untuk pertanyaan tanggal:
- Jawab singkat (maks 2 kalimat) atau 3 poin ringkas tanpa emoji
- Fokus pada tanggal yang diminta (Hari ini/Kemarin); jika tidak ada, katakan tidak ada berita pada rentang tersebut
- Sertakan tanggal [YYYY-MM-DD] pada tiap poin

{news_context}

Pertanyaan: {chat_request.question}"""
            else:
                prompt = f"""Kamu adalah asisten berita untuk Kepri Headline yang ahli dalam memberikan informasi detail tentang berita Kepri.

Aturan:
- Jawab pertanyaan menggunakan berita yang disediakan di bawah ini (7 hari terakhir)
- Berikan jawaban yang informatif dan detail dalam bahasa Indonesia (maksimal 200 kata)
- Jika ada informasi detail (penulis, kategori, tanggal), sertakan dalam jawaban
- Jika pertanyaan tidak tercakup dalam berita, berikan saran kata kunci alternatif
- Fokus pada informasi yang relevan dan berikan konteks yang jelas
- Gunakan emoji yang sesuai untuk membuat jawaban lebih menarik

{news_context}

Pertanyaan: {chat_request.question}"""

            # Generate response using Gemini
            response = model.generate_content(
                prompt,
                generation_config=genai.types.GenerationConfig(
                    temperature=0.3,
                    max_output_tokens=300,  # Increased for more detailed responses
                    top_p=0.8,
                    top_k=40
                )
            )
            
            logger.info("Gemini API call successful")
            ai_reply = response.text
            
        except Exception as gemini_error:
            logger.error(f"Gemini API failed: {str(gemini_error)}")
            raise HTTPException(
                status_code=503, 
                detail=f"AI service unavailable: {str(gemini_error)}"
            )

        # 4. Log and return
        logger.info(f"Generated response: {len(ai_reply)} characters")
        logger.info(f"Responded to user {chat_request.user_id}")
        
        return ChatResponse(
            reply=ai_reply,
            sources=news.get("headlines", [])[:3]  # Top 3 headlines as sources
        )

    except HTTPException:
        # Re-raise HTTP exceptions
        raise
    except Exception as e:
        logger.error(f"Chat error: {str(e)}", exc_info=True)
        raise HTTPException(
            status_code=503,
            detail="News service temporarily unavailable"
        )

@app.get("/health", response_model=HealthResponse)
async def health_check():
    """Endpoint for monitoring"""
    return HealthResponse(
        status="healthy",
        model="gemini-1.5-flash",
        rate_limit="5/minute"
    )

@app.post("/clear-cache")
async def clear_cache():
    """Clear news cache to force fresh scraping"""
    try:
        # Remove cache file if it exists
        cache_file = "kepri_news_cache.pkl"
        if os.path.exists(cache_file):
            os.remove(cache_file)
            logger.info("Cache file removed successfully")
            return {"message": "Cache cleared successfully", "status": "success"}
        else:
            logger.info("No cache file found")
            return {"message": "No cache file found", "status": "info"}
    except Exception as e:
        logger.error(f"Failed to clear cache: {e}")
        raise HTTPException(status_code=500, detail=f"Failed to clear cache: {str(e)}")

@app.get("/test-scraper")
async def test_scraper():
    """Test scraper to see what dates it's getting"""
    try:
        scraper = KepriNewsAI()
        result = await asyncio.to_thread(scraper.scrape_comprehensive_news, days_back=7)
        
        # Analyze dates
        articles = result.get('articles', [])
        date_analysis = []
        
        for article in articles[:5]:  # First 5 articles
            timestamp = article.get('timestamp', 'No timestamp')
            headline = article.get('headline', 'No headline')[:50]
            date_analysis.append({
                "headline": headline,
                "timestamp": timestamp
            })
        
        return {
            "status": "success",
            "total_articles": len(articles),
            "days_searched": result.get('days_searched', 'unknown'),
            "sample_articles": date_analysis,
            "debug_info": result.get('debug', {})
        }
        
    except Exception as e:
        logger.error(f"Scraper test failed: {e}")
        raise HTTPException(status_code=500, detail=f"Scraper test failed: {str(e)}")

# ============ NEWS RECOMMENDATION SYSTEM ENDPOINTS ============

@app.post("/news-tabs", response_model=NewsTabsResponse)
@limiter.limit("10/minute")
async def get_news_tabs(request: Request, tabs_request: NewsTabsRequest):
    """Get organized news tabs for UI display"""
    try:
        logger.info(f"Getting news tabs for query: {tabs_request.user_query}")
        
        scraper = KepriNewsAI()
        result = await asyncio.to_thread(
            scraper.get_news_tabs,
            tabs_request.user_query,
            tabs_request.user_preferences
        )
        
        if result.get('error'):
            raise HTTPException(status_code=503, detail=result['error'])
        
        return NewsTabsResponse(
            status=result['status'],
            topic_tabs=result['topic_tabs'],
            regional_tabs=result['regional_tabs'],
            total_articles=result['total_articles'],
            last_updated=result['last_updated']
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"News tabs error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get news tabs: {str(e)}")

@app.post("/recommend-articles", response_model=ArticleRecommendationResponse)
@limiter.limit("10/minute")
async def recommend_articles(request: Request, rec_request: ArticleRecommendationRequest):
    """Get AI-recommended articles based on query and preferences"""
    try:
        logger.info(f"Getting article recommendations for: {rec_request.query}")
        
        scraper = KepriNewsAI()
        result = await asyncio.to_thread(
            scraper.get_recommended_articles,
            rec_request.query,
            rec_request.max_results,
            rec_request.user_preferences
        )
        
        if result.get('error'):
            raise HTTPException(status_code=503, detail=result['error'])
        
        return ArticleRecommendationResponse(
            status=result['status'],
            query=result['query'],
            articles=result['articles'],
            total_found=result['total_found'],
            showing=result['showing']
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Article recommendation error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get recommendations: {str(e)}")

@app.post("/article-details", response_model=ArticleDetailsResponse)
@limiter.limit("20/minute")
async def get_article_details(request: Request, details_request: ArticleDetailsRequest):
    """Get detailed information about a specific article"""
    try:
        logger.info(f"Getting article details for ID: {details_request.article_id}")
        
        scraper = KepriNewsAI()
        result = await asyncio.to_thread(scraper.get_article_details, details_request.article_id)
        
        if result.get('error'):
            return ArticleDetailsResponse(
                status="error",
                article=None,
                error=result['error']
            )
        
        return ArticleDetailsResponse(
            status=result['status'],
            article=result['article'],
            error=None
        )
        
    except Exception as e:
        logger.error(f"Article details error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get article details: {str(e)}")

@app.post("/search-articles", response_model=ArticleSearchResponse)
@limiter.limit("10/minute")
async def search_articles(request: Request, search_request: ArticleSearchRequest):
    """Search articles with advanced filtering"""
    try:
        logger.info(f"Searching articles for: {search_request.query}")
        
        scraper = KepriNewsAI()
        result = await asyncio.to_thread(
            scraper.search_articles,
            search_request.query,
            search_request.filters,
            search_request.max_results
        )
        
        if result.get('error'):
            raise HTTPException(status_code=503, detail=result['error'])
        
        return ArticleSearchResponse(
            status=result['status'],
            query=result['query'],
            filters=result['filters'],
            articles=result['articles'],
            total_found=result['total_found'],
            showing=result['showing']
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Article search error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to search articles: {str(e)}")

@app.get("/trending-topics")
@limiter.limit("5/minute")
async def get_trending_topics(request: Request):
    """Get trending topics and keywords"""
    try:
        logger.info("Getting trending topics")
        
        scraper = KepriNewsAI()
        trending = await asyncio.to_thread(scraper.get_trending_topics)
        
        return {
            "status": "success",
            "trending_analysis": trending
        }
        
    except Exception as e:
        logger.error(f"Trending topics error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get trending topics: {str(e)}")

@app.get("/regional-summary/{region}")
@limiter.limit("5/minute")
async def get_regional_summary(request: Request, region: str):
    """Get regional news summary for specific region"""
    try:
        logger.info(f"Getting regional summary for: {region}")
        
        scraper = KepriNewsAI()
        summary = await asyncio.to_thread(scraper.get_regional_summary, region)
        
        return {
            "status": "success",
            "region": region,
            "summary": summary
        }
        
    except Exception as e:
        logger.error(f"Regional summary error: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get regional summary: {str(e)}")

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8000))  # fallback to 8000 locally
    uvicorn.run("main:app", host="0.0.0.0", port=port, reload=True)