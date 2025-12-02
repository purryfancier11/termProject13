import requests
from bs4 import BeautifulSoup
import time
import random
import logging
from datetime import datetime
import re
import chardet
from models import ArticleData

logger = logging.getLogger(__name__)

class NaverNewsAPIScraper:
    """네이버 뉴스 검색 API와 본문 스크래핑을 통합한 단일 스크래퍼"""
    
    NAVER_CLIENT_ID = "7E3JkD7_rz4GtgDJgoxc"
    NAVER_CLIENT_SECRET = "EvOlpL_RVz"

    # ⭐ 언론사 코드 매핑 (더 많은 언론사 추가)
    PRESS_CODE_TO_NAME = {
        "001": "연합뉴스", "002": "프레시안", "003": "뉴시스", "005": "국민일보",
        "006": "미디어오늘", "008": "머니투데이", "009": "매일경제",
        "011": "서울경제", "014": "파이낸셜뉴스", "015": "한국경제", "016": "헤럴드경제",
        "018": "이데일리", "020": "동아일보", "021": "문화일보", "022": "세계일보",
        "023": "조선일보", "025": "중앙일보", "028": "한겨레", "032": "경향신문",
        "047": "오마이뉴스", "052": "YTN", "055": "SBS", "056": "KBS", "057": "MBC",
        "081": "서울신문", "082": "부산일보", "084": "제주일보", "087": "강원일보",
        "088": "매일신문", "215": "한국경제TV",
        "421": "뉴스1", "422": "연합뉴스TV", "437": "JTBC", "448": "TV조선",
        "449": "채널A", "469": "한국일보", "629": "더팩트", "654": "강원도민일보",
        "656": "대전일보", "658": "국제신문",
        # 추가된/덮어써진 항목
        "374": "SBS CNBC", "417": "MBN", "123": "KBS WORLD",
        "024": "매경이코노미", "277": "아시아경제",
        "029": "디지털타임스", "030": "전자신문", "138": "디지털데일리",
        "293": "블로터", "092": "전기신문", "119": "데일리안",
        "079": "노컷뉴스", "086": "경남신문", "089": "충청일보", "090": "광주일보",
        "094": "충북일보",
        "310": "YTN사이언스",
        "243": "이코노미스트", "144": "스포츠동아",
        "311": "헤럴드POP", "312": "서울스포츠", "410": "스포츠서울",
        "004": "동양일보", "007": "일다", "010": "한국일보",
        "013": "아시아투데이", "017": "미디어펜", "019": "뉴데일리",
        "026": "중앙선데이", "031": "아이뉴스24",
        "033": "한겨레21", "050": "JTBC", "053": "비즈니스워치",
        "076": "대구MBC", "077": "MBC경남", "078": "강원MBC",
        "091": "울산매일", "093": "대전매일", "095": "제민일보",
        "096": "전남일보", "097": "전북일보", "098": "경인일보",
        "099": "중부일보", "100": "강원도민일보", "101": "충청투데이"
    }

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'ko-KR,ko;q=0.9',
            'Referer': 'https://www.naver.com/',
        })
        if self.NAVER_CLIENT_ID == "YOUR_CLIENT_ID":
            logger.error("네이버 API 클라이언트 ID와 Secret을 설정해야 합니다.")
            raise ValueError("Naver API 자격 증명이 설정되지 않았습니다.")
        logger.info("NaverNewsAPIScraper 초기화 완료")

    def search_articles(self, query: str, max_articles: int = 100, 
                       start_date: str = None, end_date: str = None, outlets: list[str] = None) -> list[dict]:
        """네이버 뉴스 API로 최신순 기사 검색"""
        logger.info(f"네이버 API 검색: '{query}', 최대 {max_articles}개, 기간: {start_date}~{end_date}")
        
        api_url = "https://openapi.naver.com/v1/search/news.json"
        headers = {
            "X-Naver-Client-Id": self.NAVER_CLIENT_ID,
            "X-Naver-Client-Secret": self.NAVER_CLIENT_SECRET,
        }
        
        all_articles = []
        seen_urls = set()
        
        display_count = 100 
        num_requests = (max_articles + display_count - 1) // display_count

        for i in range(num_requests):
            start_index = 1 + i * display_count
            if start_index > 1000: break

            params = {
                "query": query,
                "display": display_count,
                "start": start_index,
                "sort": "date"
            }
            
            try:
                response = self.session.get(api_url, headers=headers, params=params, timeout=10)
                response.raise_for_status()
                search_data = response.json()

                if 'items' not in search_data or not search_data['items']:
                    break

                for item in search_data['items']:
                    naver_link = item.get('link', '')
                    if "news.naver.com" not in naver_link or naver_link in seen_urls:
                        continue
                    
                    press_code = self._extract_press_code_from_url(naver_link)
                    if not press_code: continue

                    press_name = self.PRESS_CODE_TO_NAME.get(press_code, f"언론사({press_code})")

                    # outlets 필터링
                    if outlets and press_name.upper() not in [o.upper() for o in outlets]:
                        continue
                    
                    # 날짜 필터링
                    pub_date_str = self._format_pub_date(item.get('pubDate'))
                    if start_date or end_date:
                        article_date = self._parse_date_for_filter(pub_date_str)
                        if article_date:
                            if start_date and article_date < start_date: continue
                            if end_date and article_date > end_date: continue
                    
                    all_articles.append({
                        'title': re.sub('<.*?>', '', item.get('title', '')),
                        'url': naver_link,
                        'outlet': press_name,
                        'date': pub_date_str,
                    })
                    seen_urls.add(naver_link)
                
                time.sleep(0.3)
            
            except requests.RequestException as e:
                logger.error(f"네이버 API 요청 실패: {e}")
                break
        
        logger.info(f"검색 완료: 총 {len(all_articles)}개 기사 수집")
        return all_articles[:max_articles]

    def scrape_article_content(self, url: str, **kwargs) -> ArticleData:
        """⭐ 본문 스크래핑 - 언론사명을 URL에서도 추출하도록 개선"""
        logger.info(f"본문 스크래핑: {url[:50]}...")
        
        # ⭐ outlet이 없으면 URL에서 추출
        outlet = kwargs.get('outlet')
        if not outlet or outlet.startswith('언론사('):
            press_code = self._extract_press_code_from_url(url)
            if press_code:
                outlet = self.PRESS_CODE_TO_NAME.get(press_code, f"미등록언론사_{press_code}")
                logger.info(f"URL에서 언론사 추출: {outlet}")
            else:
                outlet = "언론사 정보 없음"
        
        title = kwargs.get('title', '제목 없음')
        date = kwargs.get('date', '')

        try:
            time.sleep(random.uniform(0.8, 1.5))
            response = self.session.get(url, timeout=10, allow_redirects=True)
            
            if response.status_code != 200:
                raise Exception(f"HTTP {response.status_code}")
            
            # 인코딩 처리
            try:
                html_content = response.content.decode('utf-8')
            except UnicodeDecodeError:
                detected = chardet.detect(response.content)
                encoding = detected['encoding'] or 'utf-8'
                html_content = response.content.decode(encoding, errors='ignore')
            
            soup = BeautifulSoup(html_content, 'html.parser')
            
            # 대표 이미지
            og_image = soup.select_one("meta[property='og:image']")
            image_url = og_image.get('content') if og_image else None

            # 본문 선택자
            selectors = [
                'article#dic_area',
                'div#articleBodyContents',
                'div#articeBody',
                '#newsEndContents',
            ]
            
            content_tag = None
            for selector in selectors:
                content_tag = soup.select_one(selector)
                if content_tag:
                    break
            
            if content_tag:
                # 노이즈 제거
                for unwanted in content_tag.select(
                    'script, style, iframe, .ad_wrap, .player_area, '
                    'figure, .caption, .relation_news, .end_photo_org, '
                    '.copyright, .reporter_area, .link_news, aside, '
                    '.ad, .banner, em.img_desc, span.end_photo_org, '
                    'strong.media_end_summary'
                ):
                    unwanted.decompose()
                
                text = content_tag.get_text(separator='\n', strip=True)
                lines = [line.strip() for line in text.splitlines() if line.strip()]
                
                # 필터링
                filtered = []
                for line in lines:
                    if len(line) < 10:
                        continue
                    if any(keyword in line for keyword in ['// flash', '@', 'ⓒ', '무단전재', '재배포 금지']):
                        continue
                    filtered.append(line)
                
                main_text = '\n'.join(filtered) if len(filtered) >= 3 else "[본문이 너무 짧음]"
            else:
                main_text = "[선택자 불일치]"

            return ArticleData(
                url=url, 
                title=title, 
                main_text=main_text,
                image_paths=[image_url] if image_url else [],
                video_paths=[],
                outlet=outlet,  # ⭐ 보장된 언론사명
                date=date,
                scraped_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            )
            
        except requests.exceptions.Timeout:
            logger.error(f"타임아웃: {url}")
            return ArticleData(url=url, title=title, main_text="[타임아웃]", outlet=outlet, date=date)
        except requests.exceptions.RequestException:
            logger.error(f"네트워크 오류: {url}")
            return ArticleData(url=url, title=title, main_text="[네트워크 오류]", outlet=outlet, date=date)
        except Exception as e:
            logger.error(f"스크래핑 실패 ({url}): {e}")
            return ArticleData(url=url, title=title, main_text=f"[오류: {type(e).__name__}]", outlet=outlet, date=date)

    def _extract_press_code_from_url(self, url: str) -> str:
        """URL에서 언론사 코드 추출"""
        match = re.search(r'/article/(\d+)/', url)
        return match.group(1) if match else None
        
    def _format_pub_date(self, date_str: str) -> str:
        """API 날짜를 YYYY.MM.DD 형식으로 변환"""
        try:
            dt = datetime.strptime(date_str, "%a, %d %b %Y %H:%M:%S %z")
            return dt.strftime("%Y.%m.%d")
        except:
            return "날짜 정보 없음"
    
    def _parse_date_for_filter(self, date_str: str) -> str:
        """YYYY.MM.DD를 YYYYMMDD로 변환 (필터링용)"""
        try:
            return date_str.replace('.', '')
        except:
            return None

# 싱글톤 인스턴스
naver_scraper = NaverNewsAPIScraper()