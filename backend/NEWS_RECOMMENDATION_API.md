# 📰 Kepri News Recommendation System API

## Overview
The Kepri News Recommendation System transforms your news scraper into a comprehensive news recommendation engine with tab-based UI support. It provides intelligent article recommendations, categorization, and personalized content discovery.

## 🚀 New Features

### 1. **News Tab Organization**
- **Topic Tabs**: Politics, Economy, Health, Transportation, Security, Culture, Sports, Social
- **Regional Tabs**: Karimun, Batam, Bintan, Lingga, Natuna, Anambas
- **Special Tabs**: Trending, Latest
- **Smart Categorization**: AI-powered article classification

### 2. **AI Recommendation Engine**
- **Relevance Scoring**: 0-100 score based on recency, quality, topic, location, and user preferences
- **Personalized Recommendations**: Based on user queries and preferences
- **Smart Filtering**: Advanced search with date, source, category filters

### 3. **Enhanced Article Metadata**
- **Rich Content**: Author, category, tags, word count, enhancement status
- **Time Information**: Human-readable "time ago" strings
- **Quality Indicators**: Enhanced content flags, source quality scores

## 📡 API Endpoints

### 1. **Get News Tabs** - `/news-tabs`
**POST** - Get organized news tabs for UI display

```json
{
  "user_query": "berita politik terbaru",
  "user_preferences": {
    "topics": ["politik", "ekonomi"],
    "locations": ["karimun", "batam"]
  }
}
```

**Response:**
```json
{
  "status": "success",
  "topic_tabs": {
    "trending": {
      "title": "🔥 Trending",
      "description": "Berita paling populer dan viral",
      "articles": [...],
      "count": 15
    },
    "politics": {
      "title": "🏛️ Politik",
      "description": "Berita politik dan pemerintahan",
      "articles": [...],
      "count": 8
    }
  },
  "regional_tabs": {
    "karimun": {
      "title": "🏝️ Karimun",
      "description": "Berita khusus dari Karimun",
      "articles": [...],
      "count": 5
    }
  },
  "total_articles": 150,
  "last_updated": "2024-01-15T10:30:00"
}
```

### 2. **Recommend Articles** - `/recommend-articles`
**POST** - Get AI-recommended articles

```json
{
  "query": "investasi di Batam",
  "max_results": 10,
  "user_preferences": {
    "topics": ["ekonomi"],
    "locations": ["batam"]
  }
}
```

**Response:**
```json
{
  "status": "success",
  "query": "investasi di Batam",
  "articles": [
    {
      "id": "a1b2c3d4",
      "headline": "Investasi Baru di Batam Capai Rp 500 Miliar",
      "excerpt": "Pemerintah Batam mengumumkan investasi baru...",
      "url": "https://kepriheadline.id/investasi-batam-500-miliar",
      "timestamp": "2024-01-15 08:30",
      "relevance_score": 95.5,
      "source": "individual",
      "author": "John Doe",
      "category": "Ekonomi",
      "tags": ["investasi", "batam", "ekonomi"],
      "word_count": 450,
      "enhanced": true,
      "time_ago": "2 jam lalu"
    }
  ],
  "total_found": 25,
  "showing": 10
}
```

### 3. **Get Article Details** - `/article-details`
**POST** - Get detailed article information

```json
{
  "article_id": "a1b2c3d4"
}
```

**Response:**
```json
{
  "status": "success",
  "article": {
    "id": "a1b2c3d4",
    "headline": "Investasi Baru di Batam Capai Rp 500 Miliar",
    "content": "Pemerintah Batam mengumumkan investasi baru yang mencapai Rp 500 miliar...",
    "url": "https://kepriheadline.id/investasi-batam-500-miliar",
    "timestamp": "2024-01-15 08:30",
    "source": "individual",
    "author": "John Doe",
    "category": "Ekonomi",
    "tags": ["investasi", "batam", "ekonomi"],
    "word_count": 450,
    "enhanced": true,
    "relevance_score": 95.5,
    "time_ago": "2 jam lalu"
  }
}
```

### 4. **Search Articles** - `/search-articles`
**POST** - Advanced article search with filters

```json
{
  "query": "kecelakaan",
  "filters": {
    "date_from": "2024-01-10",
    "date_to": "2024-01-15",
    "source": "individual",
    "min_words": 200
  },
  "max_results": 20
}
```

### 5. **Get Trending Topics** - `/trending-topics`
**GET** - Get trending topics and keywords

**Response:**
```json
{
  "status": "success",
  "trending_analysis": "🔥 **Topik Trending Kepri (5 Hari Terakhir)**\n\n**📊 Kategori Terpopuler:**\n   • Politik: 15 berita\n   • Ekonomi: 12 berita\n   • Kesehatan: 8 berita\n\n**🎯 Kata Kunci Populer:**\n   • Investasi: 8x disebutkan\n   • Pelabuhan: 6x disebutkan\n   • Pemerintah: 5x disebutkan"
}
```

### 6. **Get Regional Summary** - `/regional-summary/{region}`
**GET** - Get regional news summary

**Example:** `/regional-summary/karimun`

## 🎯 Frontend Integration Guide

### 1. **Tab-Based UI Structure**
```javascript
// Example React component structure
const NewsTabs = () => {
  const [activeTab, setActiveTab] = useState('trending');
  const [tabsData, setTabsData] = useState(null);
  
  useEffect(() => {
    fetchNewsTabs();
  }, []);
  
  const fetchNewsTabs = async () => {
    const response = await fetch('/news-tabs', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        user_query: userQuery,
        user_preferences: userPreferences
      })
    });
    const data = await response.json();
    setTabsData(data);
  };
  
  return (
    <div className="news-tabs">
      <div className="tab-headers">
        {Object.entries(tabsData?.topic_tabs || {}).map(([key, tab]) => (
          <button
            key={key}
            className={`tab-header ${activeTab === key ? 'active' : ''}`}
            onClick={() => setActiveTab(key)}
          >
            {tab.title} ({tab.count})
          </button>
        ))}
      </div>
      
      <div className="tab-content">
        {tabsData?.topic_tabs[activeTab]?.articles.map(article => (
          <ArticleCard key={article.id} article={article} />
        ))}
      </div>
    </div>
  );
};
```

### 2. **Article Card Component**
```javascript
const ArticleCard = ({ article }) => {
  const handleClick = () => {
    // Navigate to article details or open in new tab
    window.open(article.url, '_blank');
  };
  
  return (
    <div className="article-card" onClick={handleClick}>
      <div className="article-header">
        <h3>{article.headline}</h3>
        <span className="relevance-score">{article.relevance_score}%</span>
      </div>
      
      <p className="article-excerpt">{article.excerpt}</p>
      
      <div className="article-meta">
        <span className="time-ago">{article.time_ago}</span>
        <span className="source">{article.source}</span>
        {article.enhanced && <span className="enhanced">⭐</span>}
      </div>
      
      <div className="article-tags">
        {article.tags.map(tag => (
          <span key={tag} className="tag">{tag}</span>
        ))}
      </div>
    </div>
  );
};
```

### 3. **Search and Filter Interface**
```javascript
const SearchInterface = () => {
  const [query, setQuery] = useState('');
  const [filters, setFilters] = useState({});
  const [results, setResults] = useState([]);
  
  const handleSearch = async () => {
    const response = await fetch('/search-articles', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        query,
        filters,
        max_results: 20
      })
    });
    const data = await response.json();
    setResults(data.articles);
  };
  
  return (
    <div className="search-interface">
      <input
        type="text"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder="Cari berita..."
      />
      
      <div className="filters">
        <input
          type="date"
          onChange={(e) => setFilters({...filters, date_from: e.target.value})}
          placeholder="Dari tanggal"
        />
        <select onChange={(e) => setFilters({...filters, source: e.target.value})}>
          <option value="">Semua sumber</option>
          <option value="individual">Individual</option>
          <option value="current">Current</option>
        </select>
      </div>
      
      <button onClick={handleSearch}>Cari</button>
      
      <div className="search-results">
        {results.map(article => (
          <ArticleCard key={article.id} article={article} />
        ))}
      </div>
    </div>
  );
};
```

## 🔧 Configuration

### 1. **Update config.yaml**
```yaml
scraping:
  max_workers: 8
  request_delay: 1
  timeout: 8
  max_articles: 50

recommendation:
  max_tabs: 10
  articles_per_tab: 10
  trending_count: 15
  relevance_threshold: 20.0

ui:
  enable_tabs: true
  enable_search: true
  enable_filters: true
  enable_trending: true
```

### 2. **Environment Variables**
```bash
# Add to .env
NEWS_CACHE_TTL=3600
RECOMMENDATION_CACHE_TTL=1800
MAX_RECOMMENDATIONS=50
ENABLE_UI_FEATURES=true
```

## 📊 Performance Optimizations

### 1. **Caching Strategy**
- **Tab Data**: Cached for 30 minutes
- **Recommendations**: Cached for 15 minutes
- **Article Details**: Cached for 1 hour

### 2. **Rate Limiting**
- **News Tabs**: 10 requests/minute
- **Recommendations**: 10 requests/minute
- **Search**: 10 requests/minute
- **Article Details**: 20 requests/minute

### 3. **Response Optimization**
- **Pagination**: Limit articles per tab
- **Lazy Loading**: Load article details on demand
- **Compression**: GZIP compression enabled

## 🧪 Testing

### 1. **Test News Tabs**
```bash
curl -X POST "http://localhost:8000/news-tabs" \
  -H "Content-Type: application/json" \
  -d '{"user_query": "berita politik", "user_preferences": {"topics": ["politik"]}}'
```

### 2. **Test Recommendations**
```bash
curl -X POST "http://localhost:8000/recommend-articles" \
  -H "Content-Type: application/json" \
  -d '{"query": "investasi Batam", "max_results": 5}'
```

### 3. **Test Search**
```bash
curl -X POST "http://localhost:8000/search-articles" \
  -H "Content-Type: application/json" \
  -d '{"query": "kecelakaan", "filters": {"date_from": "2024-01-10"}}'
```

## 🚀 Next Steps

1. **Frontend Development**: Build React/Vue.js components
2. **User Preferences**: Implement user preference tracking
3. **Analytics**: Add user behavior analytics
4. **Mobile App**: Create mobile app with same API
5. **Real-time Updates**: WebSocket for live updates

## 📝 Notes

- All endpoints return consistent error handling
- Article IDs are 8-character hashes of URLs
- Relevance scores are 0-100 scale
- Time strings are in Indonesian format
- All responses include status and error handling

