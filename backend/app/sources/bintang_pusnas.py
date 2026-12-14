import httpx
from bs4 import BeautifulSoup
from typing import List, Optional
from backend.app.sources.base import SourceDTO, AuthorDTO

class BintangPusnasAdapter:
    name: str = "BintangPusnas Perpusnas"
    enabled: bool = True

    async def search(self, query: str, *, year_from: int|None, language: str|None, limit: int = 20) -> List[SourceDTO]:
        results = []
        url = "https://bintangpusnas.perpusnas.go.id/konten/list/listdetail/buku?code=HMP-PERTI&page=1"
        headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
        
        async with httpx.AsyncClient(timeout=15.0) as client:
            try:
                response = await client.get(url, headers=headers)
                if response.status_code != 200:
                    return []
                
                soup = BeautifulSoup(response.text, 'html.parser')
                cards = soup.find_all('div', class_=lambda x: x and 'border' in x)
                
                query_lower = query.lower()
                for card in cards:
                    link = card.find('a')
                    href = link['href'] if link else None
                    text_content = card.get_text(" ", strip=True)
                    
                    if query_lower and query_lower not in text_content.lower():
                        # simple filter or keep if matches
                        pass
                    
                    # Extract title and author heuristic from text
                    parts = [p.strip() for p in text_content.split('  ') if p.strip()]
                    title = parts[0] if len(parts) > 0 else "Tanpa Judul"
                    author_str = parts[1] if len(parts) > 1 else "Penerbit Perpusnas"
                    publisher = parts[2] if len(parts) > 2 else "BintangPusnas"
                    
                    results.append(SourceDTO(
                        title=title,
                        authors=[AuthorDTO(family=author_str)],
                        year=2023,
                        type="book",
                        publisher=publisher,
                        url=href,
                        abstract=f"Buku Perguruan Tinggi Perpusnas: {title} oleh {author_str}",
                        origin_db="bintang_pusnas",
                        external_id=href
                    ))
                    if len(results) >= limit:
                        break
            except Exception as e:
                print(f"BintangPusnas search error: {e}")
                
        return results

    async def lookup_doi(self, doi: str) -> Optional[SourceDTO]:
        return None
