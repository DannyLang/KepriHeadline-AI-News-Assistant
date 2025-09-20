import requests
from bs4 import BeautifulSoup
from typing import Dict, List
import logging
from urllib.parse import urljoin, urlparse
import re
from datetime import datetime, timedelta
import json
import pickle
import os
import time
import hashlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from requests.adapters import HTTPAdapter
from urllib.parse import urlparse


# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class SafeHttpClient:
    """HTTP client with simple per-domain rate limiting and timeouts."""
    def __init__(self, min_delay_seconds: int = 2, default_timeout: int = 10, session: requests.Session | None = None):
        self._last_request_by_domain: dict[str, float] = {}
        self.min_delay_seconds = min_delay_seconds
        self.default_timeout = default_timeout
        self.session = session or requests.Session()

    def _respect_rate_limit(self, domain: str):
        last = self._last_request_by_domain.get(domain)
        if last is None:
            return
        elapsed = time.time() - last
        if elapsed < self.min_delay_seconds:
            time.sleep(self.min_delay_seconds - elapsed)

    def get(self, url: str, headers: dict | None = None, timeout: int | None = None):
        domain = urlparse(url).netloc
        self._respect_rate_limit(domain)
        self._last_request_by_domain[domain] = time.time()
        return self.session.get(url, headers=headers, timeout=timeout or self.default_timeout)

 

class ContentExtractor:
    """Extracts article title and content from HTML."""
    def __init__(self, title_selectors: List[str] | None = None, content_selectors: List[str] | None = None):
        self.title_selectors = title_selectors or [
            'h1', 'h2', 'h1.entry-title', 'h1.post-title', '.entry-title', '.post-title'
        ]
        self.content_selectors = content_selectors or [
            '.entry-content', '.post-content', '.article-content', '.content', 'article .text', '.post-body', 'p'
        ]

    def extract_from_soup(self, soup: BeautifulSoup) -> Dict:
        title = None
        for selector in self.title_selectors:
            elem = soup.select_one(selector)
            if elem:
                text = elem.get_text(strip=True)
                if len(text) >= 5:
                    title = text
                    break
        content = ""
        for selector in self.content_selectors:
            container = soup.select_one(selector)
            if not container:
                continue
            paragraphs = container.select('p') or [container]
            parts: List[str] = []
            for p in paragraphs[:8]:
                p_text = p.get_text(strip=True)
                if len(p_text) > 20:
                    parts.append(p_text)
            if parts:
                content = ' '.join(parts)[:800]
                break
        return {"title": title, "content": content}

class NewsProcessor:
    """Processing utilities for news articles (e.g., deduplication)."""
    @staticmethod
    def deduplicate(articles: List[Dict]) -> List[Dict]:
        seen = set()
        unique: List[Dict] = []
        for article in articles:
            signature = f"{(article.get('url', '') or '')[:50]}{(article.get('headline', '') or '')[:50]}"
            hash_sig = hashlib.md5(signature.encode()).hexdigest()
            if hash_sig not in seen:
                seen.add(hash_sig)
                unique.append(article)
        return unique

class NewsRecommendationEngine:
    """AI-powered news recommendation system with scoring and categorization."""
    
    def __init__(self, location_keywords: dict, topic_keywords: dict):
        self.location_keywords = location_keywords
        self.topic_keywords = topic_keywords
        self.user_preferences = {}  # Will store user preferences
    
    def calculate_relevance_score(self, article: Dict, user_query: str = None, 
                                user_preferences: Dict = None) -> float:
        """Calculate relevance score for article recommendation."""
        score = 0.0
        headline = article.get('headline', '').lower()
        text = article.get('text', '').lower()
        timestamp = article.get('timestamp', '')
        
        # Base recency score (0-30 points)
        recency_score = self._calculate_recency_score(timestamp)
        score += recency_score
        
        # Content quality score (0-25 points)
        quality_score = self._calculate_quality_score(article)
        score += quality_score
        
        # Topic relevance score (0-25 points)
        topic_score = self._calculate_topic_score(article, user_query)
        score += topic_score
        
        # Location relevance score (0-20 points)
        location_score = self._calculate_location_score(article, user_query)
        score += location_score
        
        # User preference score (0-20 points)
        if user_preferences:
            preference_score = self._calculate_preference_score(article, user_preferences)
            score += preference_score
        
        return min(score, 100.0)  # Cap at 100
    
    def _calculate_recency_score(self, timestamp: str) -> float:
        """Calculate recency score based on article age."""
        try:
            if not timestamp:
                return 5.0
            
            article_date = self._parse_article_date(timestamp)
            if not article_date:
                return 5.0
            
            now = datetime.now()
            hours_old = (now - article_date).total_seconds() / 3600
            
            if hours_old <= 1:
                return 30.0
            elif hours_old <= 6:
                return 25.0
            elif hours_old <= 24:
                return 20.0
            elif hours_old <= 72:
                return 15.0
            elif hours_old <= 168:  # 1 week
                return 10.0
            else:
                return 5.0
        except:
            return 5.0
    
    def _calculate_quality_score(self, article: Dict) -> float:
        """Calculate content quality score."""
        score = 0.0
        
        # Length bonus
        headline_len = len(article.get('headline', ''))
        text_len = len(article.get('text', ''))
        
        if headline_len > 20:
            score += 5.0
        if text_len > 100:
            score += 10.0
        if text_len > 300:
            score += 5.0
        
        # Enhancement bonus
        if article.get('enhanced'):
            score += 5.0
        if article.get('detailed_content'):
            score += 5.0
        
        # Source quality
        source = article.get('source', '')
        if source == 'individual':
            score += 5.0
        elif source == 'current':
            score += 3.0
        
        return min(score, 25.0)
    
    def _calculate_topic_score(self, article: Dict, user_query: str = None) -> float:
        """Calculate topic relevance score."""
        if not user_query:
            return 10.0  # Neutral score if no query
        
        score = 0.0
        headline = article.get('headline', '').lower()
        text = article.get('text', '').lower()
        query_lower = user_query.lower()
        
        # Check topic keywords
        for topic, keywords in self.topic_keywords.items():
            if any(keyword in query_lower for keyword in keywords):
                if any(keyword in headline or keyword in text for keyword in keywords):
                    score += 15.0
                    break
        
        # General keyword matching
        query_words = re.findall(r'\b\w{3,}\b', query_lower)
        for word in query_words:
            if word in headline:
                score += 3.0
            elif word in text:
                score += 1.0
        
        return min(score, 25.0)
    
    def _calculate_location_score(self, article: Dict, user_query: str = None) -> float:
        """Calculate location relevance score."""
        if not user_query:
            return 10.0
        
        score = 0.0
        headline = article.get('headline', '').lower()
        text = article.get('text', '').lower()
        query_lower = user_query.lower()
        
        # Check location keywords
        for location, keywords in self.location_keywords.items():
            if location in query_lower:
                if any(keyword in headline or keyword in text for keyword in keywords):
                    score += 15.0
                    break
        
        return min(score, 20.0)
    
    def _calculate_preference_score(self, article: Dict, user_preferences: Dict) -> float:
        """Calculate user preference score."""
        score = 0.0
        
        # Preferred topics
        preferred_topics = user_preferences.get('topics', [])
        if preferred_topics:
            headline = article.get('headline', '').lower()
            text = article.get('text', '').lower()
            
            for topic in preferred_topics:
                if topic in self.topic_keywords:
                    keywords = self.topic_keywords[topic]
                    if any(keyword in headline or keyword in text for keyword in keywords):
                        score += 5.0
        
        # Preferred locations
        preferred_locations = user_preferences.get('locations', [])
        if preferred_locations:
            headline = article.get('headline', '').lower()
            text = article.get('text', '').lower()
            
            for location in preferred_locations:
                if location in self.location_keywords:
                    keywords = self.location_keywords[location]
                    if any(keyword in headline or keyword in text for keyword in keywords):
                        score += 5.0
        
        return min(score, 20.0)
    
    def _parse_article_date(self, timestamp: str) -> datetime:
        """Parse article timestamp into datetime object."""
        try:
            formats = [
                '%Y-%m-%d %H:%M', '%Y-%m-%d', '%d/%m/%Y',
                '%d %B %Y', '%d %b %Y', '%d-%m-%Y'
            ]
            
            for fmt in formats:
                try:
                    return datetime.strptime(timestamp, fmt)
                except:
                    continue
            
            return datetime.fromisoformat(timestamp.replace('Z', '+00:00').replace('+00:00', ''))
        except:
            return None

class NewsTabManager:
    """Manages news organization into tabs/categories for UI."""
    
    def __init__(self, location_keywords: dict, topic_keywords: dict):
        self.location_keywords = location_keywords
        self.topic_keywords = topic_keywords
    
    def organize_news_by_tabs(self, articles: List[Dict]) -> Dict:
        """Organize articles into tab-based structure for UI."""
        tabs = {
            'trending': {
                'title': '🔥 Trending',
                'description': 'Berita paling populer dan viral',
                'articles': [],
                'count': 0
            },
            'latest': {
                'title': '⏰ Terbaru',
                'description': 'Berita terbaru dari semua kategori',
                'articles': [],
                'count': 0
            },
            'politics': {
                'title': '🏛️ Politik',
                'description': 'Berita politik dan pemerintahan',
                'articles': [],
                'count': 0
            },
            'economy': {
                'title': '💰 Ekonomi',
                'description': 'Berita ekonomi dan bisnis',
                'articles': [],
                'count': 0
            },
            'health': {
                'title': '🏥 Kesehatan',
                'description': 'Berita kesehatan dan medis',
                'articles': [],
                'count': 0
            },
            'transportation': {
                'title': '🚗 Transportasi',
                'description': 'Berita transportasi dan infrastruktur',
                'articles': [],
                'count': 0
            },
            'security': {
                'title': '🚔 Keamanan',
                'description': 'Berita keamanan dan hukum',
                'articles': [],
                'count': 0
            },
            'culture': {
                'title': '🎭 Budaya',
                'description': 'Berita budaya dan pariwisata',
                'articles': [],
                'count': 0
            },
            'sports': {
                'title': '⚽ Olahraga',
                'description': 'Berita olahraga dan kompetisi',
                'articles': [],
                'count': 0
            },
            'social': {
                'title': '👥 Sosial',
                'description': 'Berita sosial dan masyarakat',
                'articles': [],
                'count': 0
            }
        }
        
        # Categorize articles
        for article in articles:
            self._categorize_article(article, tabs)
        
        # Sort articles within each tab by relevance/date
        for tab_key in tabs:
            if tab_key != 'trending':
                tabs[tab_key]['articles'] = sorted(
                    tabs[tab_key]['articles'], 
                    key=lambda x: x.get('relevance_score', 0), 
                    reverse=True
                )[:10]  # Limit to 10 articles per tab
            tabs[tab_key]['count'] = len(tabs[tab_key]['articles'])
        
        # Create trending tab from most relevant articles
        all_articles = []
        for tab_key in tabs:
            if tab_key != 'trending':
                all_articles.extend(tabs[tab_key]['articles'])
        
        trending_articles = sorted(
            all_articles, 
            key=lambda x: x.get('relevance_score', 0), 
            reverse=True
        )[:15]  # Top 15 trending articles
        
        tabs['trending']['articles'] = trending_articles
        tabs['trending']['count'] = len(trending_articles)
        
        return tabs
    
    def _categorize_article(self, article: Dict, tabs: Dict):
        """Categorize a single article into appropriate tabs."""
        headline = article.get('headline', '').lower()
        text = article.get('text', '').lower()
        
        # Add to latest tab
        tabs['latest']['articles'].append(article)
        
        # Categorize by topic
        topic_mapping = {
            'politics': ['politik', 'pilkada', 'bupati', 'walikota', 'gubernur', 'dprd', 'pemilu', 'pemerintah'],
            'economy': ['ekonomi', 'bisnis', 'investasi', 'perusahaan', 'industri', 'perdagangan', 'usaha'],
            'health': ['kesehatan', 'rumah sakit', 'covid', 'vaksin', 'puskesmas', 'dokter', 'medis'],
            'transportation': ['transportasi', 'jalan', 'pelabuhan', 'bandara', 'kapal', 'bus', 'lalu lintas'],
            'security': ['polisi', 'kejahatan', 'kecelakaan', 'kebakaran', 'bencana', 'keamanan', 'razia'],
            'culture': ['budaya', 'festival', 'tradisi', 'wisata', 'pariwisata', 'seni', 'acara'],
            'sports': ['olahraga', 'sepak bola', 'badminton', 'renang', 'atletik', 'kompetisi', 'turnamen'],
            'social': ['sosial', 'masyarakat', 'bantuan', 'gotong royong', 'komunitas', 'warga']
        }
        
        for topic, keywords in topic_mapping.items():
            if any(keyword in headline or keyword in text for keyword in keywords):
                tabs[topic]['articles'].append(article)
                break  # Only add to first matching category
    
    def create_regional_tabs(self, articles: List[Dict]) -> Dict:
        """Create region-specific tabs."""
        regional_tabs = {
            'karimun': {
                'title': '🏝️ Karimun',
                'description': 'Berita khusus dari Karimun',
                'articles': [],
                'count': 0
            },
            'batam': {
                'title': '🏙️ Batam',
                'description': 'Berita khusus dari Batam',
                'articles': [],
                'count': 0
            },
            'bintan': {
                'title': '🌴 Bintan',
                'description': 'Berita khusus dari Bintan/Tanjungpinang',
                'articles': [],
                'count': 0
            },
            'lingga': {
                'title': '🏔️ Lingga',
                'description': 'Berita khusus dari Lingga',
                'articles': [],
                'count': 0
            },
            'natuna': {
                'title': '🌊 Natuna',
                'description': 'Berita khusus dari Natuna',
                'articles': [],
                'count': 0
            },
            'anambas': {
                'title': '🏖️ Anambas',
                'description': 'Berita khusus dari Anambas',
                'articles': [],
                'count': 0
            }
        }
        
        # Categorize by region
        for article in articles:
            headline = article.get('headline', '').lower()
            text = article.get('text', '').lower()
            
            for region, keywords in self.location_keywords.items():
                if any(keyword in headline or keyword in text for keyword in keywords):
                    if region in regional_tabs:
                        regional_tabs[region]['articles'].append(article)
        
        # Sort and limit articles
        for region in regional_tabs:
            regional_tabs[region]['articles'] = sorted(
                regional_tabs[region]['articles'],
                key=lambda x: x.get('relevance_score', 0),
                reverse=True
            )[:10]
            regional_tabs[region]['count'] = len(regional_tabs[region]['articles'])
        
        return regional_tabs

class KepriNewsAI:
    """
    Complete Kepri News Scraper with AI Summarization, 5-Day Archive Support,
    Parallel Processing, Smart Caching, Connection Pooling, Fast Deduplication.
    Enhanced with News Recommendation System and Tab-based UI Support.
    """
    CACHE_FILE = "kepri_news_cache.pkl"
    CACHE_MAX_AGE_HOURS = 2

    def __init__(self):
        self.news_data = None
        self.last_update = None
        self.session = requests.Session()
        self.session.mount('http://', HTTPAdapter(pool_connections=10, pool_maxsize=10))
        self.session.mount('https://', HTTPAdapter(pool_connections=10, pool_maxsize=10))
        # Load config if available
        self.max_workers = 4
        min_delay = 2
        default_timeout = 10
        title_selectors = None
        content_selectors = None
        try:
            import yaml  # type: ignore
            if os.path.exists('config.yaml'):
                with open('config.yaml', 'r', encoding='utf-8') as f:
                    cfg = yaml.safe_load(f) or {}
                scraping_cfg = (cfg or {}).get('scraping', {}) or {}
                selectors_cfg = (cfg or {}).get('selectors', {}) or {}
                self.max_workers = int(scraping_cfg.get('max_workers', self.max_workers))
                min_delay = int(scraping_cfg.get('request_delay', min_delay))
                default_timeout = int(scraping_cfg.get('timeout', default_timeout))
                title_selectors = selectors_cfg.get('titles')
                content_selectors = selectors_cfg.get('content')
        except Exception as e:
            logger.debug(f"Config load failed: {e}")

        # Location keywords mapping
        self.location_keywords = {
            'karimun': ['karimun'],
            'batam': ['batam'],
            'bintan': ['bintan', 'tanjungpinang', 'tanjung pinang'],
            'lingga': ['lingga'],
            'natuna': ['natuna'],
            'anambas': ['anambas'],
            'kepri': ['kepri', 'kepulauan riau', 'riau islands', 'provinsi kepri']
        }

        # Topic keywords mapping
        self.topic_keywords = {
            'politik': ['politik', 'pilkada', 'bupati', 'walikota', 'gubernur', 'dprd', 'pemilu', 'pemerintah'],
            'ekonomi': ['ekonomi', 'bisnis', 'investasi', 'perusahaan', 'industri', 'perdagangan', 'usaha'],
            'kesehatan': ['kesehatan', 'rumah sakit', 'covid', 'vaksin', 'puskesmas', 'dokter', 'medis'],
            'pendidikan': ['pendidikan', 'sekolah', 'universitas', 'mahasiswa', 'guru', 'kuliah', 'belajar'],
            'transportasi': ['transportasi', 'jalan', 'pelabuhan', 'bandara', 'kapal', 'bus', 'lalu lintas'],
            'keamanan': ['polisi', 'kejahatan', 'kecelakaan', 'kebakaran', 'bencana', 'keamanan', 'razia'],
            'budaya': ['budaya', 'festival', 'tradisi', 'wisata', 'pariwisata', 'seni', 'acara'],
            'olahraga': ['olahraga', 'sepak bola', 'badminton', 'renang', 'atletik', 'kompetisi', 'turnamen'],
            'sosial': ['sosial', 'masyarakat', 'bantuan', 'gotong royong', 'komunitas', 'warga']
        }

        # HTTP and extraction helpers
        self.http = SafeHttpClient(min_delay_seconds=min_delay, default_timeout=default_timeout)
        self.extractor = ContentExtractor(title_selectors=title_selectors, content_selectors=content_selectors)
        self.processor = NewsProcessor()
        
        # News recommendation system
        self.recommendation_engine = NewsRecommendationEngine(
            location_keywords=self.location_keywords,
            topic_keywords=self.topic_keywords
        )
        self.tab_manager = NewsTabManager(
            location_keywords=self.location_keywords,
            topic_keywords=self.topic_keywords
        )

    # --- Smart Caching ---
    def _is_cache_valid(self):
        if not os.path.exists(self.CACHE_FILE):
            return False
        try:
            with open(self.CACHE_FILE, "rb") as f:
                cache = pickle.load(f)
            cache_time = cache.get("scrape_time")
            if not cache_time:
                return False
            cache_dt = datetime.fromisoformat(cache_time)
            return (datetime.now() - cache_dt) < timedelta(hours=self.CACHE_MAX_AGE_HOURS)
        except Exception as e:
            logger.debug(f"Cache validation failed: {e}")
            return False

    def _load_cache(self):
        try:
            with open(self.CACHE_FILE, "rb") as f:
                return pickle.load(f)
        except Exception as e:
            logger.debug(f"Cache load failed: {e}")
            return None

    def _save_cache(self, data):
        try:
            with open(self.CACHE_FILE, "wb") as f:
                pickle.dump(data, f)
        except Exception as e:
            logger.debug(f"Cache save failed: {e}")

    # --- Main Scraping ---
    def scrape_comprehensive_news(self, url: str = "https://www.kepriheadline.id/", days_back: int = 7, region: str = None) -> Dict:
        """
        Enhanced scraper with 7-day archive support, parallel processing, caching, deduplication.
        Extended to capture more historical content and provide detailed news information.
        """
        if self._is_cache_valid():
            logger.info("Using cached news data (still fresh)")
            self.news_data = self._load_cache()
            return self.news_data

        logger.info(f"🔄 Starting optimized scraping for past {days_back} days...")

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept-Language': 'id-ID,id;q=0.9,en-US;q=0.8,en;q=0.7',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Cache-Control': 'no-cache',
            'Pragma': 'no-cache'
        }

        cutoff_date = datetime.now() - timedelta(days=days_back)
        results = {}

        # Parallel scraping with extended sources
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {
                'current': executor.submit(self._scrape_current_page, url, headers),
                'archive': executor.submit(self._scrape_archive_comprehensive, url, headers, days_back),
                'sitemap': executor.submit(self._scrape_sitemap, url, headers, days_back),
                'recent_pages': executor.submit(self._scrape_recent_pages, url, headers, days_back)
            }
            for key, future in futures.items():
                try:
                    results[key] = future.result(timeout=30)
                except requests.RequestException as e:
                    logger.error(f"Network error in {key} scraping: {e}")
                    results[key] = []
                except Exception as e:
                    logger.error(f"Unexpected error in {key} scraping: {e}", exc_info=True)
                    results[key] = []

        # Combine and deduplicate (fast deduplication)
        all_articles = results['current'] + results['archive'] + results['sitemap'] + results['recent_pages']
        unique_articles = self.processor.deduplicate(all_articles)

        # Enhanced content extraction for detailed information
        enhanced_articles = self._enhance_article_content_detailed(unique_articles, headers)

        # Calculate relevance scores for all articles
        for article in enhanced_articles:
            article['relevance_score'] = self.recommendation_engine.calculate_relevance_score(article)

        # Optional regional filtering (e.g., only Karimun/Batam/Bintan/etc.)
        if region:
            region_key = region.strip().lower()
            region_keywords = self.location_keywords.get(region_key, [region_key])
            filtered_by_region = []
            for art in enhanced_articles:
                h = art.get('headline', '').lower()
                t = art.get('text', '').lower()
                u = art.get('url', '').lower()
                if any(k in h or k in t or k in u for k in region_keywords):
                    filtered_by_region.append(art)
            enhanced_articles = filtered_by_region

        # Sort by relevance score first, then by date
        final_articles = sorted(enhanced_articles, key=lambda x: (x.get('relevance_score', 0), x.get('timestamp', '')), reverse=True)

        headlines = [article['headline'] for article in final_articles[:20]]

        result = {
            'headlines': headlines,
            'articles': final_articles[:30],  # Increased to 30 articles
            'scrape_time': datetime.now().isoformat(),
            'source': 'kepriheadline.id',
            'status': 'success',
            'days_searched': days_back,
            'total_sources': 4,
            'debug': {
                'current_articles': len(results['current']),
                'archive_articles': len(results['archive']),
                'sitemap_articles': len(results['sitemap']),
                'recent_pages_articles': len(results['recent_pages']),
                'before_dedup': len(all_articles),
                'after_dedup': len(unique_articles),
                'final_processed': len(final_articles),
                'region_filter': region or 'none',
                'after_region_filter': len(enhanced_articles)
            }
        }
        self._save_cache(result)
        self.news_data = result
        self.last_update = datetime.now()
        return result

    

    # --- Enhanced Content Extraction for Detailed Information ---
    def _enhance_article_content_detailed(self, articles: List[Dict], headers: dict) -> List[Dict]:
        """Enhanced content extraction with detailed information gathering"""
        enhanced_articles = []
        with ThreadPoolExecutor(max_workers=6) as executor:
            futures = []
            for i, article in enumerate(articles):
                # Enhanced extraction for more articles to get detailed content
                if (i < 20 and article.get('source') in ['current', 'archive', 'recent_pages'] and 
                    not article.get('text', '').startswith('Artikel dari arsip:')):
                    futures.append(executor.submit(self._scrape_individual_article_detailed, article['url'], headers))
                else:
                    futures.append(None)
            
            for i, article in enumerate(articles):
                enhanced_article = article.copy()
                if futures[i]:
                    individual_data = futures[i].result(timeout=15)
                    if individual_data and len(individual_data.get('text', '')) > len(article.get('text', '')):
                        enhanced_article.update(individual_data)
                        enhanced_article['enhanced'] = True
                        enhanced_article['detailed_content'] = True
                enhanced_articles.append(enhanced_article)
        return enhanced_articles

    

    def _scrape_current_page(self, url: str, headers: dict) -> List[Dict]:
        """Scrape current homepage"""
        try:
            response = self.http.get(url, headers=headers, timeout=20)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, 'html.parser')
            
            articles = []
            
            # Multiple extraction strategies
            strategies = [
                ('h2.headline-judul', 'parent', 'Kepri specific'),
                ('article', 'self', 'Article tags'),
                ('.post', 'self', 'Post containers'),
                ('h2', 'parent', 'Generic headings')
            ]
            
            for selector, method, description in strategies:
                elements = soup.select(selector)
                logger.debug(f"Strategy '{description}': found {len(elements)} elements")
                
                for element in elements:
                    article = self._extract_article_from_element(element, method, url)
                    if article and self._is_valid_indonesian_content(article):
                        articles.append(article)
                
                if len(articles) >= 15:  # Don't over-collect from homepage
                    break
            
            return articles
            
        except requests.RequestException as e:
            logger.error(f"Current page network error: {e}")
            raise
        except Exception as e:
            logger.error(f"Current page scraping failed: {e}", exc_info=True)
            raise
    
    def _scrape_recent_pages(self, base_url: str, headers: dict, days_back: int) -> List[Dict]:
        """Scrape recent pages (page 2, 3, 4) for more historical content"""
        recent_articles = []
        
        # Try multiple recent pages
        for page_num in range(2, 6):  # Pages 2-5
            try:
                page_url = f"{base_url.rstrip('/')}/page/{page_num}/"
                logger.debug(f"Trying recent page: {page_url}")
                
                response = self.http.get(page_url, headers=headers, timeout=15)
                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, 'html.parser')
                    
                    # Extract articles from recent page
                    page_articles = self._extract_articles_from_archive_page(
                        soup, page_url, datetime.now() - timedelta(days=days_back)
                    )
                    
                    if page_articles:
                        recent_articles.extend(page_articles)
                        logger.info(f"📄 Found {len(page_articles)} articles from page {page_num}")
                    
                    # Stop if we have enough content
                    if len(recent_articles) >= 20:
                        break
                
            except requests.RequestException as e:
                logger.error(f"Recent page network error {page_num}: {e}")
                raise
            except Exception as e:
                logger.error(f"Recent page {page_num} failed: {e}", exc_info=True)
                raise
        
        return recent_articles
    
    def _scrape_archive_comprehensive(self, base_url: str, headers: dict, days_back: int) -> List[Dict]:
        """Comprehensive archive scraping with multiple strategies"""
        archive_articles = []
        
        # Archive URL patterns for Indonesian news sites
        archive_patterns = [
            "{base}/category/berita/",
            "{base}/category/news/", 
            "{base}/category/kepri/",
            "{base}/category/karimun/",
            "{base}/category/batam/",
            "{base}/category/bintan/",
            "{base}/berita/",
            "{base}/news/",
            "{base}/artikel/",
            "{base}/page/2/",
            "{base}/page/3/",
            "{base}/page/4/",
            "{base}/tag/kepri/",
            "{base}/tag/karimun/",
            "{base}/tag/batam/"
        ]
        
        cutoff_date = datetime.now() - timedelta(days=days_back)
        
        for pattern in archive_patterns:
            try:
                archive_url = pattern.format(base=base_url.rstrip('/'))
                logger.debug(f"Trying archive: {archive_url}")
                
                response = self.http.get(archive_url, headers=headers, timeout=15)
                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, 'html.parser')
                    
                    # Extract articles from archive page
                    page_articles = self._extract_articles_from_archive_page(
                        soup, archive_url, cutoff_date
                    )
                    
                    if page_articles:
                        archive_articles.extend(page_articles)
                        logger.info(f"📄 Found {len(page_articles)} articles from {archive_url}")
                    
                    # Don't overload - stop after finding good content
                    if len(archive_articles) >= 30:
                        break
                
            except requests.RequestException as e:
                logger.error(f"Archive network error {pattern}: {e}")
                raise
            except Exception as e:
                logger.error(f"Archive pattern {pattern} failed: {e}", exc_info=True)
                raise
        
        return archive_articles
    
    def _scrape_sitemap(self, base_url: str, headers: dict, days_back: int) -> List[Dict]:
        """Scrape from XML sitemap"""
        sitemap_urls = [
            f"{base_url.rstrip('/')}/sitemap.xml",
            f"{base_url.rstrip('/')}/sitemap-posts.xml",
            f"{base_url.rstrip('/')}/sitemap_index.xml",
            f"{base_url.rstrip('/')}/post-sitemap.xml"
        ]
        
        articles = []
        cutoff_date = datetime.now() - timedelta(days=days_back)
        
        for sitemap_url in sitemap_urls:
            try:
                response = self.http.get(sitemap_url, headers=headers, timeout=10)
                if response.status_code == 200:
                    soup = BeautifulSoup(response.text, 'xml')
                    urls = soup.find_all('url')
                    
                    logger.info(f"🗺️ Processing {len(urls)} URLs from sitemap")
                    
                    for url_entry in urls[:100]:  # Limit processing
                        loc = url_entry.find('loc')
                        lastmod = url_entry.find('lastmod')
                        
                        if loc and loc.text:
                            # Check if it's recent
                            if lastmod and lastmod.text:
                                try:
                                    article_date = self._parse_iso_date(lastmod.text)
                                    if article_date and article_date < cutoff_date:
                                        continue
                                except:
                                    pass
                            
                            # Try to scrape individual article
                            article = self._scrape_individual_article(loc.text, headers)
                            if article and self._is_valid_indonesian_content(article):
                                articles.append(article)
                                
                            if len(articles) >= 15:  # Limit sitemap articles
                                break
                    
                    if articles:
                        logger.info(f"✅ Sitemap {sitemap_url} yielded {len(articles)} articles")
                        break
                        
            except requests.RequestException as e:
                logger.error(f"Sitemap network error {sitemap_url}: {e}")
                raise
            except Exception as e:
                logger.error(f"Sitemap {sitemap_url} failed: {e}", exc_info=True)
                raise
        
        return articles
    
    def _extract_article_from_element(self, element, method: str, base_url: str) -> Dict:
        """Extract article data from HTML element"""
        try:
            container = element.parent if method == 'parent' else element
            
            # Find headline
            headline_selectors = ['h1', 'h2', 'h3', '.title', '.headline', '.post-title']
            headline = None
            
            for selector in headline_selectors:
                headline_elem = container.select_one(selector)
                if headline_elem:
                    headline = headline_elem.get_text(strip=True)
                    if len(headline) > 15:
                        break
            
            if not headline:
                headline = element.get_text(strip=True) if len(element.get_text(strip=True)) > 15 else None
            
            if not headline or len(headline) < 15:
                return None
            
            # Find content/excerpt
            content_selectors = ['.excerpt', '.summary', '.post-excerpt', 'p']
            content = ""
            
            for selector in content_selectors:
                content_elem = container.select_one(selector)
                if content_elem:
                    content = content_elem.get_text(strip=True)[:300]
                    if len(content) > 30 and headline.lower() not in content.lower():
                        break
            
            if not content:
                # Fallback: clean container text
                full_text = container.get_text(strip=True)
                clean_text = full_text.replace(headline, '').strip()
                if len(clean_text) > 50:
                    sentences = clean_text.split('.')
                    content = sentences[0][:250] if sentences else clean_text[:250]
            
            # Find URL
            link_elem = container.select_one('a[href]')
            article_url = urljoin(base_url, link_elem['href']) if link_elem else base_url
            
            # Extract timestamp with better fallback
            timestamp = self._extract_timestamp_from_element(container)
            if not timestamp:
                # Use current date as fallback, but mark it as estimated
                timestamp = datetime.now().strftime("%Y-%m-%d")
                logger.debug(f"No valid timestamp found for article: {headline[:50]}...")
            
            return {
                'headline': headline,
                'text': content + ('...' if len(content) > 200 else ''),
                'url': article_url,
                'timestamp': timestamp,
                'source': 'current',
                'extraction_method': method
            }
            
        except Exception as e:
            logger.error(f"Element extraction failed: {e}", exc_info=True)
            return None
    
    def _extract_articles_from_archive_page(self, soup: BeautifulSoup, page_url: str, cutoff_date: datetime) -> List[Dict]:
        """Extract articles from archive page with date filtering"""
        articles = []
        
        # Find article links
        article_links = []
        for link in soup.find_all('a', href=True):
            href = link['href']
            
            # Skip navigation links
            if any(skip in href.lower() for skip in [
                '/category/', '/tag/', '/page/', '/author/', '#', 'javascript:', 'mailto:', '/wp-'
            ]):
                continue
            
            # Look for article patterns - improved detection
            if any(pattern in href.lower() for pattern in [
                '/20', '/berita/', '/news/', '/artikel/', '-', '_', 'kepriheadline.id/'
            ]) and len(href) > 20 and not any(skip in href.lower() for skip in [
                '/category/', '/tag/', '/page/', '/author/', '#', 'javascript:', 'mailto:', '/wp-', '/feed'
            ]):
                
                title_text = link.get_text(strip=True) or link.get('title', '')
                if len(title_text) > 15:
                    article_links.append({
                        'url': urljoin(page_url, href),
                        'title': title_text,
                        'element': link
                    })
        
        # Process unique links
        seen_urls = set()
        for link_info in article_links[:20]:  # Limit processing
            if link_info['url'] in seen_urls:
                continue
            seen_urls.add(link_info['url'])
            
            # Check date if available - include articles from the past 5 days
            article_date = self._extract_date_from_context(link_info['element'])
            if article_date and article_date < cutoff_date:
                continue  # Skip articles older than 5 days
            
            # Create article with better date handling
            if article_date:
                timestamp = article_date.strftime("%Y-%m-%d %H:%M")
            else:
                # Try to extract timestamp from the article URL or element
                timestamp = self._extract_timestamp_from_element(link_info['element'])
                if not timestamp:
                    # Use current date as fallback
                    timestamp = datetime.now().strftime("%Y-%m-%d")
                    logger.debug(f"No valid timestamp found for archive article: {link_info['title'][:50]}...")
            
            article = {
                'headline': link_info['title'],
                'text': f"Artikel dari arsip: {link_info['title'][:100]}...",
                'url': link_info['url'],
                'timestamp': timestamp,
                'source': 'archive'
            }
            
            if self._is_valid_indonesian_content(article):
                articles.append(article)
        
        return articles
    
    def _scrape_individual_article(self, url: str, headers: dict) -> Dict:
        """Scrape individual article page for better content"""
        try:
            response = self.http.get(url, headers=headers, timeout=10)
            if response.status_code != 200:
                return None
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Extract via ContentExtractor
            extracted = self.extractor.extract_from_soup(soup)
            title = extracted.get('title')
            if not title:
                return None
            
            # Extract content
            content = extracted.get('content') or f"Artikel: {title}"
            
            return {
                'headline': title,
                'text': content + ('...' if len(content) > 350 else ''),
                'url': url,
                'timestamp': self._extract_timestamp_from_element(soup),
                'source': 'individual'
            }
            
        except requests.RequestException as e:
            logger.error(f"Individual article network error for {url}: {e}")
            raise
        except Exception as e:
            logger.error(f"Individual article scraping failed for {url}: {e}", exc_info=True)
            raise
    
    def _scrape_individual_article_detailed(self, url: str, headers: dict) -> Dict:
        """Enhanced individual article scraping with detailed content extraction"""
        try:
            response = self.http.get(url, headers=headers, timeout=15)
            if response.status_code != 200:
                return None
            
            soup = BeautifulSoup(response.text, 'html.parser')
            
            # Extract via ContentExtractor
            extracted = self.extractor.extract_from_soup(soup)
            title = extracted.get('title')
            if not title:
                return None
            
            # Extract detailed content with multiple strategies
            content = extracted.get('content') or f"Artikel: {title}"
            
            # Extract additional metadata
            author = self._extract_author(soup)
            category = self._extract_category(soup)
            tags = self._extract_tags(soup)
            
            # Enhanced timestamp extraction
            timestamp = self._extract_timestamp_from_element(soup)
            if not timestamp:
                timestamp = datetime.now().strftime("%Y-%m-%d")
            
            return {
                'headline': title,
                'text': content + ('...' if len(content) > 500 else ''),
                'url': url,
                'timestamp': timestamp,
                'source': 'individual',
                'author': author,
                'category': category,
                'tags': tags,
                'word_count': len(content.split()),
                'detailed_content': True
            }
            
        except requests.RequestException as e:
            logger.error(f"Detailed article network error for {url}: {e}")
            raise
        except Exception as e:
            logger.error(f"Detailed article scraping failed for {url}: {e}", exc_info=True)
            raise
    
    def _extract_author(self, soup: BeautifulSoup) -> str:
        """Extract author information"""
        author_selectors = [
            '.author', '.byline', '.post-author', '.article-author',
            'meta[name="author"]', '.writer', '.reporter'
        ]
        
        for selector in author_selectors:
            elem = soup.select_one(selector)
            if elem:
                if elem.name == 'meta':
                    return elem.get('content', '').strip()
                else:
                    return elem.get_text(strip=True)
        return ""
    
    def _extract_category(self, soup: BeautifulSoup) -> str:
        """Extract category information"""
        category_selectors = [
            '.category', '.post-category', '.article-category',
            '.breadcrumb a', '.meta-category'
        ]
        
        for selector in category_selectors:
            elem = soup.select_one(selector)
            if elem:
                return elem.get_text(strip=True)
        return ""
    
    def _extract_tags(self, soup: BeautifulSoup) -> List[str]:
        """Extract tags information"""
        tags = []
        tag_selectors = [
            '.tags a', '.post-tags a', '.article-tags a',
            '.tag-list a', '.meta-tags a'
        ]
        
        for selector in tag_selectors:
            elements = soup.select(selector)
            for elem in elements:
                tag_text = elem.get_text(strip=True)
                if tag_text and len(tag_text) > 2:
                    tags.append(tag_text)
        
        return tags[:5]  # Limit to 5 tags
    
    def _parse_article_date(self, timestamp: str) -> datetime:
        """Parse article timestamp into datetime object"""
        try:
            # Try various date formats
            formats = [
                '%Y-%m-%d %H:%M',  # 2024-01-15 14:30
                '%Y-%m-%d',        # 2024-01-15
                '%d/%m/%Y',        # 15/01/2024
                '%d %B %Y',        # 15 Januari 2024
                '%d %b %Y',        # 15 Jan 2024
                '%d-%m-%Y',        # 15-01-2024
            ]
            
            for fmt in formats:
                try:
                    return datetime.strptime(timestamp, fmt)
                except:
                    continue
            
            # Try ISO format
            return datetime.fromisoformat(timestamp.replace('Z', '+00:00').replace('+00:00', ''))
        except:
            return None
    
    def _format_date_for_display(self, timestamp: str) -> str:
        """Format timestamp for user-friendly display"""
        try:
            article_date = self._parse_article_date(timestamp)
            if not article_date:
                return timestamp
            
            now = datetime.now()
            days_ago = (now - article_date).days
            
            if days_ago == 0:
                return f"Hari ini ({article_date.strftime('%d %B %Y')})"
            elif days_ago == 1:
                return f"Kemarin ({article_date.strftime('%d %B %Y')})"
            elif days_ago <= 7:
                return f"{days_ago} hari lalu ({article_date.strftime('%d %B %Y')})"
            else:
                return article_date.strftime('%d %B %Y')
        except:
            return timestamp
    
    def _is_valid_indonesian_content(self, article: Dict) -> bool:
        """Validate if content is Indonesian news"""
        headline = article.get('headline', '').lower()
        text = article.get('text', '').lower()
        
        # Skip unwanted content
        skip_words = [
            'ads', 'advertisement', 'iklan', 'sponsor', 'menu', 'home',
            'search', 'cari', 'login', 'register', 'follow', 'share',
            'facebook', 'twitter', 'instagram', 'whatsapp', 'copyright'
        ]
        
        if any(word in headline for word in skip_words):
            return False
        
        # Must have reasonable length
        if len(headline) < 15 or len(headline) > 200:
            return False
        
        # Prefer Indonesian content
        indonesian_indicators = [
            'di', 'dan', 'yang', 'untuk', 'dari', 'ini', 'itu', 'akan',
            'kepri', 'batam', 'tanjungpinang', 'karimun', 'bintan', 'riau',
            'dengan', 'pada', 'oleh', 'tidak', 'juga', 'dapat', 'harus'
        ]
        
        return any(word in headline or word in text for word in indonesian_indicators)
    
    def _sort_articles_by_date(self, articles: List[Dict]) -> List[Dict]:
        """Sort articles by date (most recent first)"""
        def parse_date(date_string: str) -> datetime:
            try:
                # Try various date formats
                formats = ['%Y-%m-%d %H:%M', '%Y-%m-%d', '%d/%m/%Y', '%d %B %Y']
                for fmt in formats:
                    try:
                        return datetime.strptime(date_string, fmt)
                    except:
                        continue
                # If all formats fail, try ISO format
                return datetime.fromisoformat(date_string.replace('Z', '+00:00').replace('+00:00', ''))
            except:
                return datetime.now()
        
        return sorted(articles, key=lambda x: parse_date(x.get('timestamp', '')), reverse=True)
    
    def _extract_timestamp_from_element(self, element) -> str:
        """Enhanced timestamp extraction with date validation"""
        try:
            # Try <time> tag first
            time_tag = element.find('time')
            if time_tag:
                if time_tag.get('datetime'):
                    date_str = time_tag['datetime']
                    if self._is_valid_date(date_str):
                        return date_str
                time_text = time_tag.get_text(strip=True)
                if time_text and self._is_valid_date(time_text):
                    return time_text
            
            # Try meta tags
            for prop in ['article:published_time', 'datePublished', 'publishdate']:
                meta_time = element.find('meta', property=prop) or element.find('meta', attrs={'name': prop})
                if meta_time and meta_time.get('content'):
                    date_str = meta_time['content']
                    if self._is_valid_date(date_str):
                        return date_str
            
            # Try to find date in text - improved patterns with validation
            text = element.get_text()
            patterns = [
                # Full Indonesian: "29 Agustus 2024"
                r'\b\d{1,2}\s+(?:Januari|Februari|Maret|April|Mei|Juni|Juli|Agustus|September|Oktober|November|Desember)\s+\d{4}\b',
                # Short Indonesian: "4 Sep 2024"
                r'\b\d{1,2}\s+(?:Jan|Feb|Mar|Apr|Mei|Jun|Jul|Agu|Aug|Sep|Okt|Nov|Des|Dec)\s+\d{4}\b',
                # ISO format: "2024-09-04"
                r'\b\d{4}-\d{2}-\d{2}\b',
                # DD/MM/YYYY: "04/09/2024"
                r'\b\d{1,2}/\d{1,2}/\d{4}\b'
            ]
            
            for pattern in patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    date_str = match.group()
                    if self._is_valid_date(date_str):
                        return date_str
            
            # Try to find date in parent elements
            parent = element.parent
            for _ in range(3):
                if parent:
                    parent_text = parent.get_text()
                    for pattern in patterns:
                        match = re.search(pattern, parent_text, re.IGNORECASE)
                        if match:
                            date_str = match.group()
                            if self._is_valid_date(date_str):
                                return date_str
                    parent = parent.parent
                else:
                    break
            
            # If no valid date found, return None
            return None
            
        except Exception as e:
            logger.debug(f"Timestamp extraction error: {e}")
            return None
    
    def _is_valid_date(self, date_str: str) -> bool:
        """Validate if date string is reasonable (not in future, not too old)"""
        try:
            if not date_str or len(date_str.strip()) < 5:
                return False
            
            # Try to parse the date
            parsed_date = self._parse_article_date(date_str)
            if not parsed_date:
                return False
            
            # Check if date is reasonable (not in future, not older than 1 year)
            now = datetime.now()
            one_year_ago = now - timedelta(days=365)
            
            if parsed_date > now:
                logger.debug(f"Date {date_str} is in the future, skipping")
                return False
            
            if parsed_date < one_year_ago:
                logger.debug(f"Date {date_str} is too old, skipping")
                return False
            
            return True
            
        except Exception as e:
            logger.debug(f"Date validation error for {date_str}: {e}")
            return False
    
    def _extract_date_from_context(self, element) -> datetime:
        """Extract date from element context"""
        try:
            parent = element.parent
            for _ in range(5):  # Check up to 5 levels up
                if parent:
                    date_text = parent.get_text()
                    
                    # Indonesian month names
                    month_map = {
                        'januari': 1, 'februari': 2, 'maret': 3, 'april': 4,
                        'mei': 5, 'juni': 6, 'juli': 7, 'agustus': 8,
                        'september': 9, 'oktober': 10, 'november': 11, 'desember': 12,
                        'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4,
                        'mei': 5, 'jun': 6, 'jul': 7, 'agu': 8, 'aug': 8,
                        'sep': 9, 'okt': 10, 'nov': 11, 'des': 12, 'dec': 12
                    }
                    
                    # Try multiple date patterns
                    patterns = [
                        # Full Indonesian: "29 Agustus 2024"
                        r'(\d{1,2})\s+(januari|februari|maret|april|mei|juni|juli|agustus|september|oktober|november|desember)\s+(\d{4})',
                        # Short Indonesian: "4 Sep 2024"
                        r'(\d{1,2})\s+(jan|feb|mar|apr|mei|jun|jul|agu|aug|sep|okt|nov|des|dec)\s+(\d{4})',
                        # ISO format: "2024-09-04"
                        r'(\d{4})-(\d{1,2})-(\d{1,2})',
                        # DD/MM/YYYY: "04/09/2024"
                        r'(\d{1,2})/(\d{1,2})/(\d{4})'
                    ]
                    
                    for pattern in patterns:
                        match = re.search(pattern, date_text, re.IGNORECASE)
                        if match:
                            if 'iso' in pattern or '/' in pattern:
                                # ISO or DD/MM/YYYY format
                                if 'iso' in pattern:
                                    year, month, day = match.groups()
                                else:  # DD/MM/YYYY
                                    day, month, year = match.groups()
                                return datetime(int(year), int(month), int(day))
                            else:
                                # Indonesian format
                                day, month_name, year = match.groups()
                                month = month_map.get(month_name.lower(), 1)
                                if month:
                                    return datetime(int(year), month, int(day))
                    
                    parent = parent.parent
                else:
                    break
        except Exception as e:
            logger.debug(f"Date extraction error: {e}")
        
        return None
    
    def _parse_iso_date(self, date_string: str) -> datetime:
        """Parse ISO date string"""
        try:
            return datetime.fromisoformat(date_string.replace('Z', '+00:00').replace('+00:00', ''))
        except:
            return None
    
    # ============ AI SUMMARIZATION FEATURES ============
    
    def update_news_data(self, days_back: int = 5):
        """Update news database with comprehensive scraping"""
        logger.info(f"🔄 Updating news database (past {days_back} days)...")
        self.news_data = self.scrape_comprehensive_news(days_back=days_back)
        self.last_update = datetime.now()
        
        if self.news_data.get('status') == 'success':
            logger.info(f"✅ News database updated: {len(self.news_data.get('articles', []))} articles loaded")
        else:
            logger.error(f"❌ News update failed: {self.news_data.get('error', 'Unknown error')}")
    
    def find_relevant_news(self, user_query: str, max_results: int = 5) -> List[Dict]:
        """AI-powered relevant news finder with enhanced date handling"""
        if not self.news_data or self.news_data.get('status') != 'success':
            self.update_news_data()
        
        if self.news_data.get('status') != 'success':
            return []
        
        query_lower = user_query.lower()
        relevant_articles = []
        
        # Check if this is a date-specific query
        is_date_query = any(phrase in query_lower for phrase in [
            'tanggal berapa', 'kapan', 'kapan berita', 'tanggal', 'hari apa',
            'kapan terjadi', 'tanggal berita', 'kapan dipublikasi', 'kapan dirilis'
        ])
        
        for article in self.news_data.get('articles', []):
            score = 0
            headline = article.get('headline', '').lower()
            text = article.get('text', '').lower()
            timestamp = article.get('timestamp', '')
            
            # Special handling for date queries
            if is_date_query:
                # For date queries, prioritize articles with clear timestamps
                if timestamp and timestamp != 'Tidak diketahui':
                    score += 20  # High priority for articles with dates
                    # Add extra score for recent articles when asking about dates
                    try:
                        article_date = self._parse_article_date(timestamp)
                        if article_date:
                            days_old = (datetime.now() - article_date).days
                            if days_old <= 3:
                                score += 10  # Recent articles get extra boost
                    except:
                        pass
            
            # Location matching (high priority)
            for location, keywords in self.location_keywords.items():
                if location in query_lower:
                    if any(keyword in headline or keyword in text for keyword in keywords):
                        score += 15  # High score for location match
            
            # Topic matching
            for topic, keywords in self.topic_keywords.items():
                if any(keyword in query_lower for keyword in keywords):
                    if any(keyword in headline or keyword in text for keyword in keywords):
                        score += 10
            
            # Keyword matching
            query_words = re.findall(r'\b\w{3,}\b', query_lower)  # Words 3+ chars
            for word in query_words:
                if word in headline:
                    score += 8
                elif word in text:
                    score += 3
            
            # Recency bonus
            try:
                timestamp = article.get('timestamp', '')
                if timestamp:
                    # Parse date
                    article_date = None
                    for fmt in ['%Y-%m-%d %H:%M', '%Y-%m-%d']:
                        try:
                            article_date = datetime.strptime(timestamp.split()[0] if ' ' in timestamp else timestamp, fmt.split()[0])
                            break
                        except:
                            continue
                    
                    if article_date:
                        days_old = (datetime.now() - article_date).days
                        if days_old == 0:
                            score += 5  # Today's news
                        elif days_old <= 2:
                            score += 3  # Recent news
                        elif days_old <= 7:
                            score += 1  # This week
            except:
                pass
            
            # Source quality bonus
            if article.get('enhanced'):
                score += 2
            if article.get('source') == 'individual':
                score += 1
            
            if score > 0:
                article['relevance_score'] = score
                relevant_articles.append(article)
        
        # Sort by relevance and return top results
        relevant_articles.sort(key=lambda x: x['relevance_score'], reverse=True)
        return relevant_articles[:max_results]
    
    def generate_smart_summary(self, articles: List[Dict], user_query: str) -> str:
        """AI-powered news summarization with detailed information"""
        if not articles:
            # Enhanced response for no articles found
            return ("🔍 **Maaf, tidak ditemukan berita terkait**\n\n"
                   "Saya tidak menemukan berita yang relevan dengan pertanyaan Anda dari 7 hari terakhir. "
                   "Coba gunakan kata kunci yang lebih umum seperti:\n"
                   "• Nama daerah (Batam, Karimun, Bintan, Tanjungpinang)\n"
                   "• Topik umum (politik, ekonomi, kesehatan, transportasi)\n"
                   "• Kata kunci spesifik (pilkada, investasi, pelabuhan)\n\n"
                   f"🔄 *Data terakhir diperbarui: {self.last_update.strftime('%d/%m/%Y %H:%M') if self.last_update else 'Belum tersedia'}*")
        
        query_lower = user_query.lower()
        
        # Detect query type for contextual response
        is_date_query = any(phrase in query_lower for phrase in [
            'tanggal berapa', 'kapan', 'kapan berita', 'tanggal', 'hari apa',
            'kapan terjadi', 'tanggal berita', 'kapan dipublikasi', 'kapan dirilis'
        ])
        is_location_query = any(location in query_lower for location in self.location_keywords.keys())
        topic_detected = None
        for topic, keywords in self.topic_keywords.items():
            if any(keyword in query_lower for keyword in keywords):
                topic_detected = topic
                break
        
        # Build smart summary
        summary_parts = []
        
        # Header based on query type
        if is_date_query:
            summary_parts.append("📅 **Informasi Tanggal Berita:**\n")
        elif is_location_query:
            location = next((loc for loc in self.location_keywords.keys() if loc in query_lower), 'Kepri')
            summary_parts.append(f"📍 **Berita Terkini {location.title()}:**\n")
        elif topic_detected:
            topic_name = {
                'politik': 'Politik', 'ekonomi': 'Ekonomi', 'kesehatan': 'Kesehatan',
                'pendidikan': 'Pendidikan', 'transportasi': 'Transportasi', 
                'keamanan': 'Keamanan', 'budaya': 'Budaya', 'olahraga': 'Olahraga',
                'sosial': 'Sosial'
            }.get(topic_detected, topic_detected.title())
            summary_parts.append(f"📊 **Update {topic_name} Kepri:**\n")
        else:
            summary_parts.append("📰 **Rangkuman Berita Terkini:**\n")
        
        # Process articles with smart formatting and detailed information
        for i, article in enumerate(articles[:5], 1):  # Top 5 articles for more detail
            headline = article.get('headline', 'Tidak ada judul')
            text = article.get('text', 'Tidak ada ringkasan')
            timestamp = article.get('timestamp', '')
            source_type = article.get('source', 'current')
            relevance_score = article.get('relevance_score', 0)
            author = article.get('author', '')
            category = article.get('category', '')
            word_count = article.get('word_count', 0)
            
            # Clean and enhance text
            if text.startswith(('Berita tentang:', 'Artikel dari arsip:', 'Artikel:')):
                text = text.split(':', 1)[1].strip() if ':' in text else text
            
            # Time context with better date recognition
            time_indicator = self._get_time_indicator(timestamp)
            
            # Enhanced date display for date queries
            if is_date_query and timestamp:
                formatted_date = self._format_date_for_display(timestamp)
                time_indicator = f" 📅 **{formatted_date}**"
            
            # Source and quality indicators
            source_emoji = {
                'current': '🔥',
                'archive': '📰', 
                'individual': '📄',
                'sitemap': '🗺️',
                'recent_pages': '📅'
            }.get(source_type, '📰')
            
            # Quality indicator for enhanced content
            quality_indicator = ' ⭐' if article.get('enhanced') else ''
            detailed_indicator = ' 📋' if article.get('detailed_content') else ''
            
            # Relevance indicator for high-scoring articles
            relevance_indicator = ' 🎯' if relevance_score > 15 else ''
            
            # Build detailed article entry
            if is_date_query:
                # For date queries, put date prominently at the beginning
                article_entry = f"{i}. {time_indicator} **{headline}**{quality_indicator}{detailed_indicator}{relevance_indicator}"
            else:
                article_entry = f"{i}. {source_emoji} **{headline}**{time_indicator}{quality_indicator}{detailed_indicator}{relevance_indicator}"
            
            # Add metadata if available
            metadata_parts = []
            if author:
                metadata_parts.append(f"👤 {author}")
            if category:
                metadata_parts.append(f"📂 {category}")
            if word_count > 100:
                metadata_parts.append(f"📝 {word_count} kata")
            
            if metadata_parts:
                article_entry += f"\n   {' • '.join(metadata_parts)}"
            
            summary_parts.append(article_entry)
            
            # Enhanced text with more detail
            text_length = 300 if article.get('detailed_content') else 200
            summary_parts.append(f"   {text[:text_length]}{'...' if len(text) > text_length else ''}\n")
        
        # Add intelligent context
        if len(articles) > 4:
            summary_parts.append(f"📊 *Ditemukan {len(articles)} berita relevan dari 5 hari terakhir*")
        
        # Add search context
        search_stats = self.news_data.get('debug', {})
        total_articles = search_stats.get('final_processed', 0)
        if total_articles > 0:
            summary_parts.append(f"🔍 *Dicari dari {total_articles} artikel terbaru*")
        
        # Add freshness indicator
        if self.last_update:
            update_time = self.last_update.strftime("%d/%m/%Y %H:%M")
            summary_parts.append(f"\n🔄 *Data terakhir diperbarui: {update_time}*")
        
        return "\n".join(summary_parts)
    
    def _get_time_indicator(self, timestamp: str) -> str:
        """Generate contextual time indicator"""
        try:
            # Parse timestamp
            article_date = None
            for fmt in ['%Y-%m-%d %H:%M', '%Y-%m-%d']:
                try:
                    date_part = timestamp.split()[0] if ' ' in timestamp else timestamp
                    article_date = datetime.strptime(date_part, fmt.split()[0])
                    break
                except:
                    continue
            
            if not article_date:
                return ""
            
            # Calculate time difference
            now = datetime.now()
            days_ago = (now - article_date).days
            
            if days_ago == 0:
                return " (Hari ini)"
            elif days_ago == 1:
                return " (Kemarin)" 
            elif days_ago <= 7:
                return f" ({days_ago} hari lalu)"
            else:
                return f" ({article_date.strftime('%d/%m')})"
                
        except:
            return ""
    
    def answer_news_query(self, user_query: str, max_articles: int = 5) -> str:
        """Main AI method to answer user's news queries with enhanced date handling"""
        try:
            # Auto-update if data is stale (every 3 hours)
            if (not self.last_update or 
                datetime.now() - self.last_update > timedelta(hours=3)):
                self.update_news_data()
            
            # Check if this is a date-specific query
            query_lower = user_query.lower()
            is_date_query = any(phrase in query_lower for phrase in [
                'tanggal berapa', 'kapan', 'kapan berita', 'tanggal', 'hari apa',
                'kapan terjadi', 'tanggal berita', 'kapan dipublikasi', 'kapan dirilis'
            ])
            
            if is_date_query:
                # Special handling for date queries
                return self._handle_date_query(user_query, max_articles)
            
            # Find relevant articles with AI
            relevant_articles = self.find_relevant_news(user_query, max_articles)
            
            # Generate intelligent summary
            summary = self.generate_smart_summary(relevant_articles, user_query)
            
            return summary
            
        except Exception as e:
            logger.error(f"Query processing failed: {e}")
            return f"❌ **Maaf, terjadi kesalahan teknis**\n\nTidak dapat memproses pertanyaan Anda saat ini. Silakan coba lagi dalam beberapa menit.\n\n*Error: {str(e)[:100]}*"
    
    def _handle_date_query(self, user_query: str, max_articles: int = 5) -> str:
        """Special handler for date-specific queries with better date filtering"""
        try:
            # Parse the query to understand what date range is requested
            query_lower = user_query.lower()
            target_days_ago = None
            
            # Check for specific day requests
            if 'hari ini' in query_lower or 'today' in query_lower:
                target_days_ago = 0
            elif 'kemarin' in query_lower or 'yesterday' in query_lower:
                target_days_ago = 1
            elif '2 hari lalu' in query_lower or '2 hari yang lalu' in query_lower:
                target_days_ago = 2
            elif '3 hari lalu' in query_lower or '3 hari yang lalu' in query_lower:
                target_days_ago = 3
            elif 'minggu lalu' in query_lower or 'last week' in query_lower:
                target_days_ago = 7
            
            # Find articles with clear timestamps
            articles_with_dates = []
            for article in self.news_data.get('articles', []):
                timestamp = article.get('timestamp', '')
                if timestamp and timestamp != 'Tidak diketahui':
                    # Parse the article date
                    article_date = self._parse_article_date(timestamp)
                    if article_date:
                        # If specific day requested, filter by that day
                        if target_days_ago is not None:
                            days_ago = (datetime.now() - article_date).days
                            if days_ago == target_days_ago:
                                articles_with_dates.append(article)
                        else:
                            # If no specific day, include all articles with dates
                            articles_with_dates.append(article)
            
            if not articles_with_dates:
                if target_days_ago is not None:
                    day_name = {0: "hari ini", 1: "kemarin", 2: "2 hari lalu", 3: "3 hari lalu", 7: "minggu lalu"}.get(target_days_ago, f"{target_days_ago} hari lalu")
                    return (f"📅 **Tidak Ada Berita untuk {day_name.title()}**\n\n"
                           f"Maaf, tidak ditemukan berita untuk {day_name} dalam database saat ini. "
                           f"Coba tanyakan tentang hari lain atau topik tertentu.")
                else:
                    return ("📅 **Informasi Tanggal Tidak Tersedia**\n\n"
                           "Maaf, tidak ada berita dengan informasi tanggal yang jelas dalam database saat ini. "
                           "Coba tanyakan tentang topik tertentu untuk mendapatkan berita terbaru.")
            
            # Sort by date (most recent first)
            articles_with_dates.sort(key=lambda x: self._parse_article_date(x.get('timestamp', '')) or datetime.min, reverse=True)
            
            # Take top articles
            relevant_articles = articles_with_dates[:max_articles]
            
            # Generate date-focused summary
            if target_days_ago is not None:
                day_name = {0: "Hari Ini", 1: "Kemarin", 2: "2 Hari Lalu", 3: "3 Hari Lalu", 7: "Minggu Lalu"}.get(target_days_ago, f"{target_days_ago} Hari Lalu")
                summary_parts = [f"📅 **Berita dari {day_name}:**\n"]
            else:
                summary_parts = ["📅 **Informasi Tanggal Berita Terkini:**\n"]
            
            for i, article in enumerate(relevant_articles, 1):
                headline = article.get('headline', 'Tidak ada judul')
                timestamp = article.get('timestamp', '')
                formatted_date = self._format_date_for_display(timestamp)
                
                summary_parts.append(f"{i}. 📅 **{formatted_date}** - {headline}")
                
                # Add brief content if available
                text = article.get('text', '')
                if text and len(text) > 50:
                    summary_parts.append(f"   {text[:150]}{'...' if len(text) > 150 else ''}")
                summary_parts.append("")
            
            # Add context
            summary_parts.append(f"📊 *Total {len(articles_with_dates)} berita ditemukan*")
            
            if self.last_update:
                update_time = self.last_update.strftime("%d/%m/%Y %H:%M")
                summary_parts.append(f"🔄 *Data terakhir diperbarui: {update_time}*")
            
            return "\n".join(summary_parts)
            
        except Exception as e:
            logger.error(f"Date query handling failed: {e}")
            return f"❌ **Maaf, terjadi kesalahan saat mencari informasi tanggal**\n\n*Error: {str(e)[:100]}*"
    
    def get_regional_summary(self, region: str = "kepri") -> str:
        """Get comprehensive regional news summary"""
        try:
            if not self.news_data or self.news_data.get('status') != 'success':
                self.update_news_data()
            
            if self.news_data.get('status') != 'success':
                return "❌ Tidak dapat mengakses data berita saat ini."
            
            region_lower = region.lower()
            regional_articles = []
            
            # Find all articles related to the region
            for article in self.news_data.get('articles', []):
                headline = article.get('headline', '').lower()
                text = article.get('text', '').lower()
                
                # Check if article is about the region
                if region_lower in self.location_keywords:
                    keywords = self.location_keywords[region_lower]
                    if any(keyword in headline or keyword in text for keyword in keywords):
                        regional_articles.append(article)
                
            if not regional_articles:
                return f"🔍 Tidak ditemukan berita khusus untuk {region.title()} dalam 5 hari terakhir."
            
            # Group by topics
            topic_groups = {}
            for article in regional_articles:
                headline = article.get('headline', '').lower()
                text = article.get('text', '').lower()
                
                topic_found = False
                for topic, keywords in self.topic_keywords.items():
                    if any(keyword in headline or keyword in text for keyword in keywords):
                        if topic not in topic_groups:
                            topic_groups[topic] = []
                        topic_groups[topic].append(article)
                        topic_found = True
                        break
                
                if not topic_found:
                    if 'umum' not in topic_groups:
                        topic_groups['umum'] = []
                    topic_groups['umum'].append(article)
            
            # Build comprehensive summary
            summary_parts = [f"🏛️ **Rangkuman Berita {region.title()} (5 Hari Terakhir)**\n"]
            
            # Add topic summaries
            topic_names = {
                'politik': '🏛️ Politik', 'ekonomi': '💰 Ekonomi', 'kesehatan': '🏥 Kesehatan',
                'pendidikan': '🎓 Pendidikan', 'transportasi': '🚗 Transportasi',
                'keamanan': '🚔 Keamanan', 'budaya': '🎭 Budaya', 'olahraga': '⚽ Olahraga',
                'sosial': '👥 Sosial', 'umum': '📰 Berita Umum'
            }
            
            for topic, articles in sorted(topic_groups.items()):
                topic_name = topic_names.get(topic, f"📰 {topic.title()}")
                summary_parts.append(f"**{topic_name}** ({len(articles)} berita):")
                
                for i, article in enumerate(articles[:3], 1):  # Top 3 per topic
                    headline = article.get('headline', 'No title')
                    time_indicator = self._get_time_indicator(article.get('timestamp', ''))
                    summary_parts.append(f"   {i}. {headline[:80]}...{time_indicator}")
                
                if len(articles) > 3:
                    summary_parts.append(f"   ...dan {len(articles) - 3} berita lainnya")
                summary_parts.append("")
            
            # Add statistics
            summary_parts.append(f"📊 **Total: {len(regional_articles)} berita dari {len(topic_groups)} kategori**")
            
            if self.last_update:
                update_time = self.last_update.strftime("%d/%m/%Y %H:%M")
                summary_parts.append(f"🔄 *Data terakhir diperbarui: {update_time}*")
            
            return "\n".join(summary_parts)
            
        except Exception as e:
            logger.error(f"Regional summary failed: {e}")
            return f"❌ Tidak dapat membuat ringkasan regional: {str(e)}"
    
    def get_trending_topics(self) -> str:
        """Identify and return trending topics"""
        try:
            if not self.news_data or self.news_data.get('status') != 'success':
                self.update_news_data()
            
            # Count topic occurrences
            topic_counts = {}
            keyword_counts = {}
            
            for article in self.news_data.get('articles', []):
                headline = article.get('headline', '').lower()
                text = article.get('text', '').lower()
                
                # Count topics
                for topic, keywords in self.topic_keywords.items():
                    if any(keyword in headline or keyword in text for keyword in keywords):
                        topic_counts[topic] = topic_counts.get(topic, 0) + 1
                
                # Count important keywords
                important_keywords = ['covid', 'pilkada', 'investasi', 'pelabuhan', 'bandara', 'wisata', 'festival']
                for keyword in important_keywords:
                    if keyword in headline or keyword in text:
                        keyword_counts[keyword] = keyword_counts.get(keyword, 0) + 1
            
            # Build trending summary
            summary_parts = ["🔥 **Topik Trending Kepri (5 Hari Terakhir)**\n"]
            
            # Top topics
            if topic_counts:
                sorted_topics = sorted(topic_counts.items(), key=lambda x: x[1], reverse=True)
                summary_parts.append("**📊 Kategori Terpopuler:**")
                
                topic_names = {
                    'politik': 'Politik', 'ekonomi': 'Ekonomi', 'kesehatan': 'Kesehatan',
                    'transportasi': 'Transportasi', 'keamanan': 'Keamanan', 'budaya': 'Budaya'
                }
                
                for topic, count in sorted_topics[:5]:
                    topic_name = topic_names.get(topic, topic.title())
                    summary_parts.append(f"   • {topic_name}: {count} berita")
                summary_parts.append("")
            
            # Hot keywords
            if keyword_counts:
                sorted_keywords = sorted(keyword_counts.items(), key=lambda x: x[1], reverse=True)
                summary_parts.append("**🎯 Kata Kunci Populer:**")
                for keyword, count in sorted_keywords[:5]:
                    summary_parts.append(f"   • {keyword.title()}: {count}x disebutkan")
                summary_parts.append("")
            
            # Regional activity
            region_activity = {}
            for article in self.news_data.get('articles', []):
                headline = article.get('headline', '').lower()
                text = article.get('text', '').lower()
                
                for region, keywords in self.location_keywords.items():
                    if any(keyword in headline or keyword in text for keyword in keywords):
                        region_activity[region] = region_activity.get(region, 0) + 1
            
            if region_activity:
                sorted_regions = sorted(region_activity.items(), key=lambda x: x[1], reverse=True)
                summary_parts.append("**🗺️ Aktivitas Berita per Wilayah:**")
                for region, count in sorted_regions[:5]:
                    summary_parts.append(f"   • {region.title()}: {count} berita")
            
            if self.last_update:
                update_time = self.last_update.strftime("%d/%m/%Y %H:%M")
                summary_parts.append(f"\n🔄 *Analisis berdasarkan {len(self.news_data.get('articles', []))} artikel*")
                summary_parts.append(f"🔄 *Data terakhir diperbarui: {update_time}*")
            
            return "\n".join(summary_parts)
            
        except Exception as e:
            logger.error(f"Trending analysis failed: {e}")
            return f"❌ Tidak dapat menganalisis trending topics: {str(e)}"
    
    # ============ NEWS RECOMMENDATION SYSTEM ============
    
    def get_news_tabs(self, user_query: str = None, user_preferences: Dict = None) -> Dict:
        """Get organized news tabs for UI display."""
        try:
            if not self.news_data or self.news_data.get('status') != 'success':
                self.update_news_data()
            
            if self.news_data.get('status') != 'success':
                return {"error": "Tidak dapat mengakses data berita saat ini."}
            
            articles = self.news_data.get('articles', [])
            
            # Recalculate relevance scores with user context
            for article in articles:
                article['relevance_score'] = self.recommendation_engine.calculate_relevance_score(
                    article, user_query, user_preferences
                )
            
            # Organize into tabs
            topic_tabs = self.tab_manager.organize_news_by_tabs(articles)
            regional_tabs = self.tab_manager.create_regional_tabs(articles)
            
            return {
                'status': 'success',
                'topic_tabs': topic_tabs,
                'regional_tabs': regional_tabs,
                'total_articles': len(articles),
                'last_updated': self.last_update.isoformat() if self.last_update else None
            }
            
        except Exception as e:
            logger.error(f"News tabs generation failed: {e}")
            return {"error": f"Gagal membuat tab berita: {str(e)}"}
    
    def get_recommended_articles(self, user_query: str, max_results: int = 10, 
                               user_preferences: Dict = None) -> Dict:
        """Get AI-recommended articles based on user query and preferences."""
        try:
            if not self.news_data or self.news_data.get('status') != 'success':
                self.update_news_data()
            
            if self.news_data.get('status') != 'success':
                return {"error": "Tidak dapat mengakses data berita saat ini."}
            
            articles = self.news_data.get('articles', [])
            
            # Calculate relevance scores
            for article in articles:
                article['relevance_score'] = self.recommendation_engine.calculate_relevance_score(
                    article, user_query, user_preferences
                )
            
            # Sort by relevance score
            recommended = sorted(articles, key=lambda x: x.get('relevance_score', 0), reverse=True)
            
            # Format for UI
            formatted_articles = []
            for article in recommended[:max_results]:
                formatted_article = {
                    'id': hashlib.md5(article.get('url', '').encode()).hexdigest()[:8],
                    'headline': article.get('headline', ''),
                    'excerpt': article.get('text', '')[:200] + '...' if len(article.get('text', '')) > 200 else article.get('text', ''),
                    'url': article.get('url', ''),
                    'timestamp': article.get('timestamp', ''),
                    'relevance_score': round(article.get('relevance_score', 0), 1),
                    'source': article.get('source', ''),
                    'author': article.get('author', ''),
                    'category': article.get('category', ''),
                    'tags': article.get('tags', []),
                    'word_count': article.get('word_count', 0),
                    'enhanced': article.get('enhanced', False),
                    'time_ago': self._get_time_ago(article.get('timestamp', ''))
                }
                formatted_articles.append(formatted_article)
            
            return {
                'status': 'success',
                'query': user_query,
                'articles': formatted_articles,
                'total_found': len(recommended),
                'showing': len(formatted_articles)
            }
            
        except Exception as e:
            logger.error(f"Article recommendation failed: {e}")
            return {"error": f"Gagal merekomendasikan artikel: {str(e)}"}
    
    def get_article_details(self, article_id: str) -> Dict:
        """Get detailed information about a specific article."""
        try:
            if not self.news_data or self.news_data.get('status') != 'success':
                return {"error": "Tidak dapat mengakses data berita saat ini."}
            
            articles = self.news_data.get('articles', [])
            
            # Find article by ID (URL hash)
            target_article = None
            for article in articles:
                article_hash = hashlib.md5(article.get('url', '').encode()).hexdigest()[:8]
                if article_hash == article_id:
                    target_article = article
                    break
            
            if not target_article:
                return {"error": "Artikel tidak ditemukan."}
            
            # Return detailed article information
            return {
                'status': 'success',
                'article': {
                    'id': article_id,
                    'headline': target_article.get('headline', ''),
                    'content': target_article.get('text', ''),
                    'url': target_article.get('url', ''),
                    'timestamp': target_article.get('timestamp', ''),
                    'source': target_article.get('source', ''),
                    'author': target_article.get('author', ''),
                    'category': target_article.get('category', ''),
                    'tags': target_article.get('tags', []),
                    'word_count': target_article.get('word_count', 0),
                    'enhanced': target_article.get('enhanced', False),
                    'relevance_score': target_article.get('relevance_score', 0),
                    'time_ago': self._get_time_ago(target_article.get('timestamp', ''))
                }
            }
            
        except Exception as e:
            logger.error(f"Article details retrieval failed: {e}")
            return {"error": f"Gagal mengambil detail artikel: {str(e)}"}
    
    def search_articles(self, query: str, filters: Dict = None, max_results: int = 20) -> Dict:
        """Search articles with advanced filtering options."""
        try:
            if not self.news_data or self.news_data.get('status') != 'success':
                self.update_news_data()
            
            if self.news_data.get('status') != 'success':
                return {"error": "Tidak dapat mengakses data berita saat ini."}
            
            articles = self.news_data.get('articles', [])
            filtered_articles = []
            
            query_lower = query.lower()
            
            for article in articles:
                headline = article.get('headline', '').lower()
                text = article.get('text', '').lower()
                timestamp = article.get('timestamp', '')
                
                # Text search
                if query_lower in headline or query_lower in text:
                    # Apply filters if provided
                    if filters:
                        if not self._apply_filters(article, filters):
                            continue
                    
                    # Calculate relevance score
                    article['relevance_score'] = self.recommendation_engine.calculate_relevance_score(
                        article, query
                    )
                    filtered_articles.append(article)
            
            # Sort by relevance
            filtered_articles.sort(key=lambda x: x.get('relevance_score', 0), reverse=True)
            
            # Format results
            formatted_articles = []
            for article in filtered_articles[:max_results]:
                formatted_article = {
                    'id': hashlib.md5(article.get('url', '').encode()).hexdigest()[:8],
                    'headline': article.get('headline', ''),
                    'excerpt': article.get('text', '')[:150] + '...' if len(article.get('text', '')) > 150 else article.get('text', ''),
                    'url': article.get('url', ''),
                    'timestamp': article.get('timestamp', ''),
                    'relevance_score': round(article.get('relevance_score', 0), 1),
                    'source': article.get('source', ''),
                    'time_ago': self._get_time_ago(article.get('timestamp', ''))
                }
                formatted_articles.append(formatted_article)
            
            return {
                'status': 'success',
                'query': query,
                'filters': filters or {},
                'articles': formatted_articles,
                'total_found': len(filtered_articles),
                'showing': len(formatted_articles)
            }
            
        except Exception as e:
            logger.error(f"Article search failed: {e}")
            return {"error": f"Gagal mencari artikel: {str(e)}"}
    
    def _apply_filters(self, article: Dict, filters: Dict) -> bool:
        """Apply search filters to article."""
        try:
            # Date filter
            if 'date_from' in filters or 'date_to' in filters:
                article_date = self._parse_article_date(article.get('timestamp', ''))
                if article_date:
                    if 'date_from' in filters:
                        from_date = datetime.strptime(filters['date_from'], '%Y-%m-%d')
                        if article_date.date() < from_date.date():
                            return False
                    if 'date_to' in filters:
                        to_date = datetime.strptime(filters['date_to'], '%Y-%m-%d')
                        if article_date.date() > to_date.date():
                            return False
            
            # Source filter
            if 'source' in filters:
                if article.get('source', '') != filters['source']:
                    return False
            
            # Category filter
            if 'category' in filters:
                if filters['category'].lower() not in article.get('category', '').lower():
                    return False
            
            # Min word count filter
            if 'min_words' in filters:
                if article.get('word_count', 0) < filters['min_words']:
                    return False
            
            return True
            
        except Exception as e:
            logger.debug(f"Filter application error: {e}")
            return True  # Include article if filter fails
    
    def _get_time_ago(self, timestamp: str) -> str:
        """Get human-readable time ago string."""
        try:
            if not timestamp:
                return "Waktu tidak diketahui"
            
            article_date = self._parse_article_date(timestamp)
            if not article_date:
                return "Waktu tidak diketahui"
            
            now = datetime.now()
            diff = now - article_date
            
            if diff.days > 0:
                return f"{diff.days} hari lalu"
            elif diff.seconds > 3600:
                hours = diff.seconds // 3600
                return f"{hours} jam lalu"
            elif diff.seconds > 60:
                minutes = diff.seconds // 60
                return f"{minutes} menit lalu"
            else:
                return "Baru saja"
                
        except Exception as e:
            logger.debug(f"Time ago calculation error: {e}")
            return "Waktu tidak diketahui"

# Main usage functions
def scrape_news(url: str = "https://www.kepriheadline.id/", include_archive: bool = True, days_back: int = 5) -> Dict:
    """
    Legacy function for backward compatibility
    """
    scraper = KepriNewsAI()
    return scraper.scrape_comprehensive_news(url, days_back if include_archive else 1)

def create_news_chatbot() -> KepriNewsAI:
    """
    Create a new AI-powered news chatbot instance
    """
    return KepriNewsAI()

# Enhanced test function
if __name__ == "__main__":
    print("=== KEPRI NEWS AI SCRAPER & CHATBOT ===\n")
    logging.getLogger().setLevel(logging.DEBUG)
    news_ai = KepriNewsAI()
    print("🔄 Testing comprehensive scraping...")
    result = news_ai.scrape_comprehensive_news(days_back=5)
    print(f"\n=== SCRAPING RESULTS ===")
    print(f"Status: {result.get('status', 'unknown')}")
    print(f"Headlines found: {len(result.get('headlines', []) )}")
    print(f"Articles found: {len(result.get('articles', []) )}")
    print(f"Days searched: {result.get('days_searched', 0)}")
    if result.get('debug'):
        debug = result['debug']
        print(f"\n=== DETAILED STATS ===")
        print(f"Current page articles: {debug.get('current_articles', 0)}")
        print(f"Archive articles: {debug.get('archive_articles', 0)}")
        print(f"Sitemap articles: {debug.get('sitemap_articles', 0)}")
        print(f"Before deduplication: {debug.get('before_dedup', 0)}")
        print(f"After deduplication: {debug.get('after_dedup', 0)}")
        print(f"Final processed: {debug.get('final_processed', 0)}")
    if result.get('error'):
        print(f"❌ Error: {result['error']}")
        exit()
    print(f"\n=== SAMPLE ARTICLES BY RECENCY ===")
    for i, article in enumerate(result.get('articles', [])[:5], 1):
        headline = article.get('headline', 'No headline')
        timestamp = article.get('timestamp', 'No timestamp')
        source = article.get('source', 'unknown')
        enhanced = '⭐' if article.get('enhanced') else ''
        print(f"{i}. [{source.upper()}]{enhanced} {headline}")
        print(f"   📅 {timestamp}")
        print(f"   📝 {article.get('text', 'No text')[:100]}...")
        print()
    print("=== AI CHATBOT TESTING ===\n")
    test_queries = [
        "Apa kabar terbaru dari Karimun?",
        "Berita politik hari ini di Kepri",
        "Update transportasi di Batam minggu ini",
        "Bagaimana situasi ekonomi terkini?",
        "Ada berita pendidikan terbaru tidak?"
    ]
    for query in test_queries:
        print(f"👤 **User:** {query}")
        response = news_ai.answer_news_query(query)
        print(f"🤖 **AI:** {response}")
        print("-" * 80 + "\n")
    print("=== REGIONAL SUMMARY TEST ===\n")
    regional_summary = news_ai.get_regional_summary("karimun")
    print(regional_summary)
    print("-" * 80 + "\n")
    print("=== TRENDING TOPICS TEST ===\n")
    trending = news_ai.get_trending_topics()
    print(trending)