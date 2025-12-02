# 📁 scrapers/__init__.py

# 모든 스크래퍼를 naver_scraper 하나로 통일합니다.
from .naver_api_scraper import naver_scraper

# SCRAPER_MAP을 생성합니다.
# 어떤 언론사 이름이 들어오든 naver_scraper를 반환하도록 하는 것이 핵심입니다.
SCRAPER_MAP = {}

# NaverNewsAPIScraper가 알고 있는 모든 언론사 이름을 가져와 동적으로 맵을 생성합니다.
# 이렇게 하면 '프레시안', '미디어오늘' 등도 모두 naver_scraper를 사용하게 됩니다.
for name in naver_scraper.PRESS_CODE_TO_NAME.values():
    # 소문자와 원래 이름 모두 키로 추가하여 실수를 방지합니다.
    SCRAPER_MAP[name.lower()] = naver_scraper
    SCRAPER_MAP[name] = naver_scraper

# ⭐⭐⭐ 핵심 해결책: 기본값(default) 스크래퍼를 지정합니다. ⭐⭐⭐
# 만약 PRESS_CODE_TO_NAME에 없는 새로운 언론사가 나타나더라도
# naver_scraper를 사용하도록 하여 'NoneType' 오류를 원천 차단합니다.
from collections import defaultdict
SCRAPER_MAP = defaultdict(lambda: naver_scraper, SCRAPER_MAP)


print(f"✅ 총 {len(naver_scraper.PRESS_CODE_TO_NAME)}개 언론사 스크래퍼 통합 완료 (Naver API 기반)")