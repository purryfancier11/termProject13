import requests
import logging
from pathlib import Path
import time
import os
from urllib.parse import urljoin, urlparse
from typing import List, Dict

# --- 로거 설정 ---
logger = logging.getLogger(__name__)

# --- 원래 ScraperStrategy 클래스 (이름만 BaseScraper로 변경) ---
class BaseScraper:
    """모든 스크레이퍼의 부모 클래스 (원래 ScraperStrategy 클래스)"""
    def __init__(self):
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }
        self.session = requests.Session()
        self.session.headers.update(self.headers)
        Path("downloads").mkdir(exist_ok=True)
        # 이 변수는 각 스크레이퍼가 개별적으로 갖도록 __init__에 남겨둡니다.
        self.downloaded_video_urls = set()

    def get_article_list(self, max_articles: int = 10) -> List[Dict[str, str]]:
        raise NotImplementedError("get_article_list 메서드를 구현해야 합니다")

    def scrape_article_content(self, url: str, thumbnail_url: str = None, enable_whisper: bool = True):
        # 이 메서드는 KBS 코드가 잘못 들어가 있었습니다. 각자 구현해야 하므로 비워둡니다.
        raise NotImplementedError("scrape_article_content 메서드를 구현해야 합니다")
    
    # --- 아래는 ScraperStrategy에 있던 공통 헬퍼 함수들입니다. 그대로 복사합니다. ---
    def _is_valid_url(self, url: str) -> bool:
        try:
            result = urlparse(url)
            return all([result.scheme, result.netloc])
        except:
            return False
    
    def _clean_text(self, text: str) -> str:
        if not text: return ""
        lines = [line.strip() for line in text.split('\n') if line.strip()]
        return '\n'.join(lines)
    
    def _generate_filename(self, media_type: str, index: int, ext: str) -> str:
        timestamp = int(time.time() * 1000)
        return f"downloads/{media_type}_{timestamp}_{index}.{ext}"

    def _get_file_extension(self, url: str, content_type: str, media_type: str) -> str:
        type_map = {
            'image/jpeg': 'jpg', 'image/jpg': 'jpg', 'image/png': 'png',
            'image/gif': 'gif', 'image/webp': 'webp', 'image/bmp': 'bmp', 'image/svg+xml': 'svg'
        }
        if content_type in type_map: return type_map[content_type]
        parsed_url = urlparse(url)
        if parsed_url.path:
            path_parts = parsed_url.path.split('.')
            if len(path_parts) > 1:
                ext = path_parts[-1].lower()
                valid_exts = ['jpg', 'jpeg', 'png', 'gif', 'webp', 'bmp', 'svg', 'mp4', 'avi', 'mov']
                if ext in valid_exts and len(ext) <= 4: return 'jpg' if ext == 'jpeg' else ext
        return 'jpg' if media_type == 'image' else 'mp4'
    
    def _remove_contact_info(self, text: str) -> str:
        if not text: return ""
        import re
        cutoff_patterns = ['■ 제보하기', '[사진 출처']
        for pattern in cutoff_patterns:
            if pattern in text: text = text.split(pattern)[0]
        individual_patterns = [
            r'KBS제보.*?채널\s*추가', r'유튜브.*?구독해주세요!?',
            r'\d{2,4}[-\s]?\d{3,4}[-\s]?\d{4}', r'[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}',
        ]
        for pattern in individual_patterns:
            text = re.sub(pattern, '', text, flags=re.IGNORECASE)
        text = re.sub(r'\n\s*\n+', '\n\n', text)
        return text.strip()