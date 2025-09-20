# Test Questions for Kepri News Chatbot

## Date-Specific Queries (Test the fixed date parsing)

### Basic Date Queries
1. `berikan berita dari 2 hari lalu`
2. `tanggal berapa berita terbaru?`
3. `kapan berita terakhir dipublikasi?`
4. `berita kemarin apa saja?`
5. `hari ini ada berita apa?`
6. `berita 3 hari lalu`
7. `minggu lalu ada berita apa?`

### Specific Date Requests
8. `berikan berita dari hari ini`
9. `berita kemarin di Karimun`
10. `2 hari lalu ada kejadian apa di Batam?`
11. `tanggal berapa berita kecelakaan terbaru?`
12. `kapan berita politik terakhir?`

## Location-Based Queries

### Regional News
13. `berita terbaru dari Karimun`
14. `apa kabar Batam hari ini?`
15. `berita Bintan minggu ini`
16. `update Tanjungpinang`
17. `kejadian di Kepri`
18. `berita Natuna terbaru`

## Topic-Based Queries

### Politics
19. `berita politik Kepri`
20. `pilkada terbaru`
21. `bupati Karimun`
22. `pemerintah daerah`

### Economy
23. `berita ekonomi Batam`
24. `investasi di Kepri`
25. `pelabuhan terbaru`
26. `bisnis di Karimun`

### Transportation
27. `transportasi Kepri`
28. `bandara Batam`
29. `pelabuhan Tanjungpinang`
30. `jalan raya Karimun`

### Health
31. `kesehatan di Kepri`
32. `rumah sakit Batam`
33. `covid di Karimun`
34. `puskesmas terbaru`

### Security
35. `keamanan Kepri`
36. `polisi di Batam`
37. `kecelakaan Karimun`
38. `kejahatan terbaru`

### Education
39. `pendidikan di Kepri`
40. `sekolah Batam`
41. `universitas Karimun`
42. `guru di Tanjungpinang`

## Mixed Queries (Date + Location + Topic)

43. `berita politik Karimun kemarin`
44. `kecelakaan di Batam 2 hari lalu`
45. `investasi di Kepri minggu ini`
46. `kesehatan di Tanjungpinang hari ini`
47. `transportasi di Karimun kemarin`

## Edge Cases and Error Handling

### No Results Expected
48. `berita dari 1 tahun lalu`
49. `kejadian di Jakarta`
50. `berita internasional`
51. `teknologi terbaru`

### Ambiguous Queries
52. `berita terbaru`
53. `apa yang terjadi?`
54. `update terbaru`
55. `kejadian penting`

## Gratitude and Greetings (Test response handling)

56. `terima kasih`
57. `halo`
58. `hai`
59. `bye`
60. `sampai jumpa`

## Detailed Information Requests

61. `berikan detail berita kecelakaan`
62. `siapa penulis berita terbaru?`
63. `kategori berita apa saja?`
64. `berapa kata artikel terbaru?`
65. `sumber berita dari mana?`

## Trending and Summary Requests

66. `topik trending Kepri`
67. `berita populer hari ini`
68. `ringkasan minggu ini`
69. `kejadian penting Kepri`
70. `update terbaru semua`

---

## How to Test

### Using cURL (Command Line)
```bash
curl -X 'POST' \
  'http://localhost:8000/chat' \
  -H 'accept: application/json' \
  -H 'Content-Type: application/json' \
  -d '{
  "question": "berikan berita dari 2 hari lalu",
  "user_id": "test_user"
}'
```

### Using Postman
1. Method: POST
2. URL: `http://localhost:8000/chat`
3. Headers: `Content-Type: application/json`
4. Body (raw JSON):
```json
{
  "question": "berikan berita dari 2 hari lalu",
  "user_id": "test_user"
}
```

### Expected Response Format
```json
{
  "reply": "📅 **Berita dari 2 Hari Lalu:**\n\n1. 📅 **2 hari lalu (3 September 2024)** - [Headline]\n   [Content...]\n\n📊 *Total X berita ditemukan*\n🔄 *Data terakhir diperbarui: DD/MM/YYYY HH:MM*",
  "sources": ["Headline 1", "Headline 2", "Headline 3"]
}
```

## Test Checklist

- [ ] Date queries return correct dates (not 2025)
- [ ] "2 hari lalu" shows articles from 2 days ago
- [ ] Location queries work (Karimun, Batam, Bintan, etc.)
- [ ] Topic queries work (politik, ekonomi, kesehatan, etc.)
- [ ] Mixed queries work (location + topic + date)
- [ ] Gratitude responses work
- [ ] Error handling works for no results
- [ ] Detailed information is included (author, category, word count)
- [ ] Date formatting is user-friendly
- [ ] No "Topik ini tidak dibahas" responses for valid queries

## Priority Tests (Most Important)

1. **berikan berita dari 2 hari lalu** - Test the main issue that was fixed
2. **tanggal berapa berita terbaru?** - Test date query handling
3. **berita terbaru dari Karimun** - Test location + date
4. **berita politik kemarin** - Test topic + date
5. **terima kasih** - Test gratitude handling


