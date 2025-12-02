import requests
from models import ArticleData  # ⭐ 이 줄 추가
from scrapers.base_scraper import BaseScraper
from bs4 import BeautifulSoup
import os
from urllib.parse import urljoin, urlparse, parse_qs
import yt_dlp
import google.generativeai as genai
import configparser
import logging
from pathlib import Path
import time
import json
from typing import List, Dict, Optional, Any
from dataclasses import dataclass
import hashlib
from datetime import datetime, timedelta
from wordcloud import WordCloud
import matplotlib.pyplot as plt
import base64
from io import BytesIO
from collections import Counter
from konlpy.tag import Okt  # 한국어 형태소 분석기
from scrapers import SCRAPER_MAP
from analytics.statistics_analyzer import StatisticsAnalyzer
from analytics.chart_generator import ChartGenerator
import re # ⭐⭐⭐ 이 줄을 추가하세요! ⭐⭐⭐
from kiwipiepy import Kiwi
# 로깅 설정


logging.basicConfig(
    level=logging.INFO, 
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('news_analyzer.log', encoding='utf-8'),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)




class AnalysisEngine:
    """뉴스 분석 엔진 메인 클래스"""
    
# ⭐⭐⭐ 여기에 추가 ⭐⭐⭐
    # ⭐⭐⭐ 보너스 수정: 중복된 __init__ 함수를 하나로 합칩니다. ⭐⭐⭐
    def __init__(self, media_processor):
        """Kiwi, Gemini, 통계 분석기 등을 모두 초기화합니다."""
        self.kiwi = Kiwi()
        logger.info("Kiwi 형태소 분석기 초기화 완료")
        
        self.media_processor = media_processor
        self.gemini_model = None
        self.cache = {}
        self._initialize_gemini()

        self.statistics_analyzer = StatisticsAnalyzer()
        self.chart_generator = ChartGenerator()


    ### 👉 여기에 붙여넣으세요! (들여쓰기 주의) ###
    def _get_stopwords(self) -> set:
        """한국어 불용어 사전"""
        return {
            '이', '가', '을', '를', '은', '는', '에', '에서', '의', '도', '만',
            '과', '와', '로', '으로', '부터', '까지', '에게', '한테',
            '기자', '것', '등', '및', '대', '위', '년', '월', '일', '시', '분',
            '통해', '따라', '대한', '관련', '최근', '오늘', '어제', '당시',
            '기사', '보도', '취재', '인터뷰', '밝혔다', '전했다', '말했다',
            '있다', '없다', '하다', '되다', '이다', '아니다', '같다', '많다',
            '있는', '없는', '하는', '되는', '이는', '같은', '크다', '작다',
            '앵커', '리포트', '취재', '현장', '영상', '화면', '자막', '설명',
            '겁니다', '습니다', '합니다', '됩니다', '입니다',
            '때문', '만큼', '인해', '의해', '위해', '해서', '되어', '있어',
            '이런', '저런', '그런', '어떤', '어느', '무슨', '모든', '여러',
        }

    def _initialize_gemini(self):
        """Gemini API 초기화 - 개선된 버전"""
        try:
            config = configparser.ConfigParser()
            config_path = Path('config.ini')
            
            if not config_path.exists():
                logger.error("config.ini 파일을 찾을 수 없습니다")
                self._create_sample_config()
                return
            
            config.read(config_path, encoding='utf-8')
            
            if not config.has_section('gemini') or not config.has_option('gemini', 'api_key'):
                logger.error("config.ini에 Gemini 설정이 없습니다")
                return
            
            api_key = config.get('gemini', 'api_key').strip()
            if not api_key or api_key == 'YOUR_GEMINI_API_KEY_HERE':
                logger.error("유효한 Gemini API 키를 설정해주세요")
                return
                
            genai.configure(api_key=api_key)
            

            # ⭐⭐⭐ 안전 필터 완전 해제 (뉴스 분석용) ⭐⭐⭐
            safety_settings = [
                {"category": "HARM_CATEGORY_HARASSMENT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_HATE_SPEECH", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_SEXUALLY_EXPLICIT", "threshold": "BLOCK_NONE"},
                {"category": "HARM_CATEGORY_DANGEROUS_CONTENT", "threshold": "BLOCK_NONE"},
                
            ]

            # 모델 설정
            generation_config = {
                "temperature": 0.3,
                "top_p": 0.8,
                "top_k": 40,
                "max_output_tokens": 16384,
                "candidate_count": 1,  # 명시적으로 1개만 요청
            }
            
            self.gemini_model = genai.GenerativeModel(
                'gemini-2.5-flash',
                generation_config=generation_config,
                safety_settings=safety_settings # safety_settings 파라미터 추가!
            )
            
            logger.info("Gemini API 초기화 완료")
            
        except Exception as e:
            logger.error(f"Gemini API 초기화 실패: {e}")
    
    def _create_sample_config(self):
        """샘플 설정 파일 생성"""
        config = configparser.ConfigParser()
        config.add_section('gemini')
        config.set('gemini', 'api_key', 'YOUR_GEMINI_API_KEY_HERE')
        
        with open('config.ini', 'w', encoding='utf-8') as f:
            config.write(f)
        
        logger.info("샘플 config.ini 파일이 생성되었습니다. API 키를 설정해주세요.")

    def get_supported_outlets(self) -> List[str]:
        """지원하는 언론사 목록 반환 (300개)"""
        from scrapers.naver_api_scraper import NaverNewsAPIScraper
        
        outlets = list(NaverNewsAPIScraper.PRESS_CODES.keys())
        logger.info(f"지원 언론사 수: {len(outlets)}개")
        
        return outlets

    def get_latest_news_list(self, media_outlet: str, max_articles: int = 10) -> List[Dict[str, str]]:
        """최신 뉴스 목록 가져오기"""
        scraper = SCRAPER_MAP.get(media_outlet.lower())
        if not scraper:
            raise ValueError(f"지원하지 않는 언론사: {media_outlet}. 지원 언론사: {self.get_supported_outlets()}")
        
        try:
            return scraper.get_article_list(max_articles=max_articles)
        except Exception as e:
            logger.error(f"뉴스 목록 가져오기 실패: {e}")
            return []
        
    # ⭐⭐⭐ 이 함수를 클래스 내부에 새로 추가하세요! ⭐⭐⭐
    def extract_keywords_from_titles(self, articles: List[Dict], top_n: int = 10) -> List[str]:
        """ 여러 뉴스 제목에서 명사를 추출하여 빈도수 높은 키워드를 반환합니다. """
        if not self.kiwi:
            logger.warning("Kiwi가 초기화되지 않아 키워드 추출을 건너뜁니다.")
            return []

        # 불용어 사전 (대시보드용으로 조금 더 강화)
        stopwords = self._get_stopwords() | {'속보', '종합', '포토', '영상', '단독', '앵커', '뉴스', '오늘'}

        # 모든 제목을 하나의 텍스트로 합칩니다.
        all_titles = " ".join([article.get('title', '') for article in articles])
        if not all_titles:
            return []

        # Kiwi를 사용해 명사 추출
        tokens = self.kiwi.tokenize(all_titles)
        nouns = [
            token.form for token in tokens
            if token.tag in ['NNG', 'NNP']  # 일반 명사, 고유 명사
            and len(token.form) >= 2
            and token.form not in stopwords
        ]

        # 가장 빈번하게 나타난 명사 순서대로 반환
        return [word for word, count in Counter(nouns).most_common(top_n)]    

    def extract_keywords_from_query(self, user_query: str) -> tuple:
        """
        개선된 키워드 추출 (단일 키워드 → 본문 기반 그룹핑)
        
        Returns:
            (main_keyword: str, secondary_keywords: List[str], days_ago: int)
        """
        if not self.gemini_model:
            return ([user_query.strip()], [], 30)  # ⭐ 리스트로 반환
        
        prompt = f"""다음 질문에서 핵심 키워드 1개만 추출하세요.

    사용자 질문: "{user_query}"

    **규칙**:
    1. 가장 포괄적인 키워드 1개 (예: "캄보디아", "부동산", "이재명")
    2. 너무 좁히지 말기 ("캄보디아 범죄" ❌ → "캄보디아" ✅)
    3. 날짜 힌트 감지 (최근, 어제, 이번주 등)

    JSON 형식으로만 답변:
    {{
        "main_keyword": "캄보디아",
        "days_ago": 30
    }}"""

        try:
            response = self.gemini_model.generate_content(prompt)
            response_text = response.text.strip()
            
            if '```json' in response_text:
                response_text = response_text.split('```json')[1].split('```')[0].strip()
            
            result = json.loads(response_text)
            
            main_keyword = result.get('main_keyword', user_query)
            days_ago = result.get('days_ago', 30)
            
            logger.info(f"추출된 키워드: '{main_keyword}', 날짜 범위: {days_ago}일")
            
            # ⭐⭐⭐ 핵심 수정: 항상 리스트로 반환
            return ([main_keyword], [], days_ago)
            
        except Exception as e:
            logger.error(f"키워드 추출 실패: {e}")
            return ([user_query.strip()], [], 30)  # ⭐ 폴백도 리스트로
   


    def calculate_topic_importance(self, topic: str, articles: List[Dict], 
                                user_query: str, all_articles_count: int) -> float:
        """
        ✅ 개선된 중요도 계산 - 더 관대하고 실용적인 버전
        
        주요 개선사항:
        1. 기사 수 비율 점수 상향 (소수 기사도 의미 있게)
        2. 언론사 다양성 점수 완화
        3. 키워드 매칭 기준 완화
        4. "기타" 페널티 감소
        """
        try:
            # "기타" 주제는 자동으로 최하위 점수
            if topic == "기타":
                logger.info(f"주제 '{topic}'는 기타 그룹으로 중요도 5.0점 고정")
                return 5.0  # 0점보다는 높게 (완전히 무시되지 않도록)
            
            # ========================================
            # 1️⃣ 객관적 점수 (60%) - 더 관대하게
            # ========================================
            
            # 1-1. 기사 수 비율 (0~30점) - ✅ 상향 조정
            article_ratio = len(articles) / max(all_articles_count, 1)
            
            # ✅ 개선: 비선형 스케일링으로 소수 기사도 의미 부여
            if article_ratio >= 0.3:  # 30% 이상
                article_score = 30
            elif article_ratio >= 0.2:  # 20~30%
                article_score = 25
            elif article_ratio >= 0.1:  # 10~20%
                article_score = 20
            elif article_ratio >= 0.05:  # 5~10% - ✅ 여기부터 의미 있음
                article_score = 15
            else:  # 5% 미만
                article_score = max(10, article_ratio * 200)  # 최소 10점 보장

            # 1-2. 언론사 다양성 (0~20점) - ✅ 완화
            outlets = set(art.get('outlet', 'unknown') for art in articles)
            
            # ✅ 개선: 언론사당 점수 증가 + 단일 언론사도 기본 점수
            if len(outlets) >= 4:
                outlet_diversity_score = 20
            elif len(outlets) == 3:
                outlet_diversity_score = 16
            elif len(outlets) == 2:
                outlet_diversity_score = 12
            else:  # 1개 언론사
                outlet_diversity_score = 8  # ✅ 기본 8점 보장
            
            # 1-3. 최신성 (0~10점) - 기존 유지
            from datetime import datetime
            recent_count = 0
            now = datetime.now()
            
            for article in articles:
                date_str = article.get('date', '')
                if date_str:
                    try:
                        article_date = datetime.strptime(date_str, "%Y.%m.%d")
                        if (now - article_date).days <= 1:  # 최근 24시간
                            recent_count += 1
                    except:
                        pass
            
            recency_score = (recent_count / len(articles)) * 10 if articles else 0
            
            objective_score = article_score + outlet_diversity_score + recency_score
            
            # ========================================
            # 2️⃣ 사용자 의도 점수 (40%) - ✅ 완화
            # ========================================
            
            # 2-1. 검색 키워드 추출 (더 관대하게)
            import re
            
            # ✅ 개선: 한글 + 영문 + 숫자 조합 모두 추출
            query_keywords = re.findall(r'[가-힣a-zA-Z0-9]{2,}', user_query)
            
            # 불용어 제거 (기존보다 축소)
            stopwords = {'최근', '관련', '사건', '이슈', '뉴스', '대해', '알려', '찾아', '보여'}
            query_keywords = [kw.lower() for kw in query_keywords if kw not in stopwords]
            
            # 2-2. 주제명 키워드 매칭 (0~25점) - ✅ 부분 매칭 허용
            topic_match_score = 0
            topic_lower = topic.lower()
            
            for keyword in query_keywords[:5]:  # 최대 5개 키워드
                keyword_lower = keyword.lower()
                
                # ✅ 개선: 부분 일치도 점수 부여
                if keyword_lower in topic_lower or topic_lower in keyword_lower:
                    topic_match_score += 8  # 완전 일치 8점
                elif any(char in topic_lower for char in keyword_lower if len(char) > 1):
                    topic_match_score += 3  # 부분 일치 3점
            
            topic_match_score = min(topic_match_score, 25)  # 최대 25점
            
            # 2-3. 기사 제목 키워드 빈도 (0~15점) - 기존 유지
            keyword_freq = 0
            for article in articles:
                title = article.get('title', '').lower()
                for keyword in query_keywords[:5]:
                    keyword_freq += title.lower().count(keyword.lower())
            
            avg_keyword_freq = keyword_freq / len(articles) if articles else 0
            keyword_freq_score = min(avg_keyword_freq * 5, 15)
            
            intent_score = topic_match_score + keyword_freq_score
            
            # ========================================
            # 3️⃣ 최종 점수 계산
            # ========================================
            final_score = (objective_score * 0.6) + (intent_score * 0.4)
            
            # ✅ 개선: 최소 점수 보장 (너무 낮으면 의미 없음)
            if len(articles) >= 2 and final_score < 15:
                final_score = 15  # 최소 15점 보장
            
            # 점수 범위 제한
            final_score = max(5, min(final_score, 100))
            
            logger.info(f"""
    ┌─ 주제 중요도: '{topic}' 
    ├─ 📊 객관 점수: {objective_score:.1f}/60
    │  ├─ 기사 비율: {article_score:.1f}/30 ({len(articles)}/{all_articles_count})
    │  ├─ 언론사: {outlet_diversity_score:.1f}/20 ({len(outlets)}개사)
    │  └─ 최신성: {recency_score:.1f}/10
    ├─ 🎯 의도 점수: {intent_score:.1f}/40
    │  ├─ 주제 매칭: {topic_match_score:.1f}/25
    │  └─ 제목 빈도: {keyword_freq_score:.1f}/15
    └─ ✅ 최종: {final_score:.1f}/100
            """)
            
            return final_score
            
        except Exception as e:
            logger.error(f"중요도 계산 실패: {e}")
            import traceback
            traceback.print_exc()
            return 50.0  # 에러 시 중간값


    # ============================================
    # 📌 주요 변경사항 요약
    # ============================================
    """
    Before (엄격한 버전):
    - 기사 5% 미만 → 거의 0점
    - 언론사 1개 → 2점
    - 키워드 완전 일치만 인정
    - 최소 점수 보장 없음

    After (관대한 버전):
    - 기사 5% 미만 → 최소 10점 보장
    - 언론사 1개 → 8점 (4배 증가)
    - 키워드 부분 일치도 인정
    - 2개 이상 기사면 최소 15점 보장
    - "기타" 그룹도 5점 부여 (완전히 사라지지 않음)

    결과:
    ✅ AI 관련 기사 3개 → 약 30~40점 예상
    ✅ 캄보디아 사기 관련 기사 5개 → 약 50~60점 예상
    ✅ "기타" 그룹 → 5점 (여전히 최하위지만 존재감 유지)
    """


    def search_multi_outlet(self, query: str, outlets: List[str] = None, 
                        max_per_outlet: int = 10) -> Dict[str, List[Dict]]:
        """⭐ 네이버 API로 여러 언론사 동시 검색 (날짜 필터 제거)"""
        if outlets is None:
            outlets = ['kbs', 'sbs', 'ytn', 'yonhap']
        
        logger.info(f"네이버 API 통합 검색: {outlets}, 키워드: '{query}'")
        
        from scrapers.naver_api_scraper import naver_scraper
        
        try:
            # ⭐ start_date, end_date 파라미터 완전 제거
            all_articles = naver_scraper.search_articles(
                query=query,
                max_articles=max_per_outlet * len(outlets)
            )
            
            # 언론사별로 분류
            all_results = {outlet: [] for outlet in outlets}
            
            for article in all_articles:
                detected_outlet = article.get('outlet', 'unknown').lower()
                for target_outlet in outlets:
                    if target_outlet.lower() in detected_outlet or detected_outlet in target_outlet.lower():
                        all_results[target_outlet].append(article)
                        break
            
            for outlet, articles in all_results.items():
                logger.info(f"{outlet.upper()}: {len(articles)}개")
            
            return all_results
            
        except Exception as e:
            logger.error(f"네이버 API 검색 실패: {e}")
            return {outlet: [] for outlet in outlets}

       
    def analyze_multiple_articles(self, articles_by_outlet: Dict[str, List[Dict]], 
                                original_query: str,
                                full_articles: List[Dict] = None,
                                enable_ocr: bool = False,
                                enable_whisper: bool = False) -> Dict[str, Any]:
        """여러 기사를 종합 분석하고, 통계 및 차트까지 생성합니다."""
        
        logger.info("=== 종합 분석 시작 (통계/차트 포함) ===")
        
        all_articles_content = []
        article_metadata = []
        processed_articles_by_outlet = {}

        # ⭐⭐⭐ 이 부분을 추가하세요 (함수 맨 앞에) ⭐⭐⭐
        seen_titles = set()  # 중복 체크용
        
        # ⭐ 1단계: 모든 기사 본문 수집
        if full_articles:
            logger.info(f"제공된 {len(full_articles)}개의 기사 원문을 재사용합니다.")
            
            for article in full_articles:
                title = article.get('title', '')
                url = article.get('url', '')  # ✅ URL도 함께 확인
                
                # ✅ 제목이 유효하지 않으면 URL로 중복 검사
                if not title or len(title) < 5 or title == "제목 없음":
                    # URL로 중복 검사
                    if url in seen_titles:
                        logger.info(f"중복 기사 건너뛰기 (URL 기준): {url[:50]}...")
                        continue
                    seen_titles.add(url)
                else:
                    # 제목 정규화 (공백/특수문자 제거)
                    normalized_title = re.sub(r'[\s\[\]「」\(\)]+', '', title)
                    
                    # ✅ 정규화된 제목이 너무 짧으면 URL로 검사
                    if len(normalized_title) < 3:
                        if url in seen_titles:
                            continue
                        seen_titles.add(url)
                    else:
                        if normalized_title in seen_titles:
                            logger.info(f"중복 기사 건너뛰기: {title[:40]}...")
                            continue
                        seen_titles.add(normalized_title)
                
                
                all_articles_content.append(article)
                
                outlet = article.get('outlet', 'unknown')
                if outlet not in processed_articles_by_outlet:
                    processed_articles_by_outlet[outlet] = []
                
                processed_articles_by_outlet[outlet].append({'title': article['title']})
                article_metadata.append({
                    'outlet': outlet,
                    'title': article['title'],
                    'url': article['url'],
                    'date': article.get('date', '날짜 정보 없음')
                })
        else:
            # 기존 스크래핑 로직 (여기도 중복 체크 추가)
            logger.info("기사 원문이 제공되지 않아 새로 스크래핑을 시작합니다.")
            for outlet, articles in articles_by_outlet.items():
                processed_articles_by_outlet[outlet] = []
                for article in articles[:20]:
                    try:
                        title = article.get('title', '')
                        normalized_title = re.sub(r'[\s\[\]【】\(\)]+', '', title)
                        
                        # ⭐ 중복 체크
                        if normalized_title in seen_titles:
                            logger.info(f"중복 기사 건너뛰기: {title[:40]}...")
                            continue
                        
                        seen_titles.add(normalized_title)
                        
                        logger.info(f"[{outlet}] {article['title'][:50]}... 수집 중")
                        
                        scraper = SCRAPER_MAP.get(outlet.lower())
                        # ⭐ 검색 결과의 메타데이터를 kwargs로 전달
                        article_data = scraper.scrape_article_content(
                            article['url'],
                            title=article.get('title', '제목 없음'),  # 제목 전달
                            outlet=outlet,
                            date=article.get('date', ''),
                            thumbnail_url=article.get('thumbnail_url'),
                            enable_whisper=enable_whisper
                        )

                        # ⭐ 제목이 실패한 경우 원래 검색 결과의 제목 사용
                        if article_data.title in ["제목 없음", "오류", ""] or len(article_data.title) < 5:
                            article_data.title = article.get('title', '제목 정보 없음')
                            logger.info(f"제목을 검색 결과에서 복원: {article_data.title[:40]}...")
                        
                        # OCR, Whisper는 새로 스크래핑할 때만 수행
                        if enable_ocr and article_data.image_paths: self._process_images_ocr(article_data)
                        if enable_whisper and article_data.video_paths: self._process_videos_whisper(article_data)
                        
                        content_data = {
                            'outlet': outlet, 
                            'title': article_data.title, 
                            'content': article_data.main_text,
                            'url': article_data.url, # full_articles 형식 통일
                            'date': article.get('date', '날짜 정보 없음') # full_articles 형식 통일
                        }
                        all_articles_content.append(content_data)

                        processed_articles_by_outlet[outlet].append({'title': article_data.title})
                        article_metadata.append({
                            'outlet': outlet, 
                            'title': article_data.title, 
                            'url': article_data.url,
                            'date': article.get('date', '날짜 정보 없음')
                        })
                        
                    except Exception as e:
                        logger.error(f"기사 수집 실패: {article['url']}, {e}")
                        continue
        
        if not all_articles_content:
            return {'error': '분석할 기사를 수집하지 못했습니다.', 'articles': []}
        
        logger.info(f"총 {len(all_articles_content)}개 기사 수집 완료")
        
        # 2단계: Gemini로 종합 분석
        analysis_result = self._generate_comprehensive_analysis(all_articles_content, original_query)
        
        # 3단계: 꼬리 질문 생성
        follow_up_questions = self._generate_follow_up_questions(analysis_result, original_query)
        
        # 4단계: 워드 클라우드 생성
        wordcloud_image = self.generate_wordcloud(all_articles_content)

        # ⭐ 5단계: 통계 계산 및 차트 생성 (기존 190~210줄 근처)
        logger.info("통계 계산 및 차트 생성 시작...")
        outlet_stats = self.statistics_analyzer.calculate_outlet_stats(processed_articles_by_outlet)
        outlet_keywords = self.statistics_analyzer.calculate_outlet_keywords(all_articles_content)
        keyword_freq = self.statistics_analyzer.calculate_keyword_frequency(all_articles_content)

        # ✅ 새로운 분석 추가
        outlet_frames = self.statistics_analyzer.analyze_outlet_frames(all_articles_content)
        sentiment_analysis_result = self.statistics_analyzer.analyze_sentiment_distribution(all_articles_content)  # ⭐ 이름 통일!
        controversy_structure = self.statistics_analyzer.extract_controversy_structure(all_articles_content)

        # ✅ 차트 생성 (이름 확인!)
        outlet_chart_b64 = self.chart_generator.generate_outlet_comparison_chart(outlet_stats)  # ⭐ 이 함수 필요!
        keyword_chart_b64 = self.chart_generator.generate_keyword_chart(keyword_freq)
        frame_radar_chart = self.chart_generator.generate_outlet_frame_radar(outlet_frames)
        sentiment_pie_chart = self.chart_generator.generate_sentiment_pie(sentiment_analysis_result['distribution'])  # ⭐ 여기!
        controversy_chart = self.chart_generator.generate_controversy_network(controversy_structure)

        logger.info("통계 계산 및 차트 생성 완료")

        # ⭐ 6단계: 모든 결과를 하나로 합쳐서 반환 (기존 230~250줄 근처)
        return {
            'summary': analysis_result.get('summary', ''),
            'key_points': analysis_result.get('key_points', []),
            'controversies': analysis_result.get('controversies', []),
            'outlet_comparison': analysis_result.get('outlet_comparison', {}),
            'keywords': analysis_result.get('keywords', []),
            
            'follow_up_questions': follow_up_questions,
            'source_articles': article_metadata,
            'total_articles': len(all_articles_content),
            'wordcloud_image': wordcloud_image,
            'statistics': {
                'outlet_stats': outlet_stats,
                'outlet_keywords': outlet_keywords,
                'keyword_frequency': keyword_freq,
                'total_articles_processed': sum(stats['total_count'] for stats in outlet_stats.values())
            },
            'charts': {
                'outlet_comparison': outlet_chart_b64,
                'keyword_frequency': keyword_chart_b64,
                'outlet_frame_comparison': frame_radar_chart,
                'sentiment_distribution': sentiment_pie_chart,  # ⭐ 이름 통일!
                'controversy_network': controversy_chart
            },
            'sentiment_rationale': sentiment_analysis_result['rationale']  # ⭐ 추가!
        }

    def group_articles_by_topic(self, articles_by_outlet: Dict[str, List[Dict]], 
                                original_query: str) -> Dict[str, List[Dict]]:
        """
        ⭐ 개선: 제목 + 본문 첫 500자 기반 정밀 그룹핑
        
        예: "캄보디아" 검색 → AI가 본문 읽고 "범죄", "정치", "경제" 등으로 분류
        """
        
        if not self.gemini_model:
            # 폴백: 전체 반환
            all_articles = []
            for outlet, articles in articles_by_outlet.items():
                for article in articles:
                    article['outlet'] = outlet
                    all_articles.append(article)
            return {"전체": {"articles": all_articles, "summary": "전체 기사"}}
        
        logger.info("⚡ 스마트 그룹핑 시작 (본문 기반)...")
        
        # ⭐ 1단계: 각 기사의 본문 일부를 스크래핑
        enriched_articles = []
        MAX_ARTICLES = 100  # 최대 50개까지만 분석
        
        all_articles_list = []
        for outlet, articles in articles_by_outlet.items():
            for article in articles:
                article['outlet'] = outlet
                all_articles_list.append(article)
        
        all_articles_list.sort(key=lambda x: x.get('date', ''), reverse=True)
        articles_to_process = all_articles_list[:MAX_ARTICLES]
        
        for i, article in enumerate(articles_to_process):
            try:
                scraper = SCRAPER_MAP.get(article['outlet'].lower())
                
                # 본문 첫 500자만 빠르게 가져오기
                article_data = scraper.scrape_article_content(
                    article['url'], 
                    thumbnail_url=article.get('thumbnail_url'),
                    enable_whisper=False
                )
                
                # 제목 복구 (실패 시)
                if article_data.title in ["제목 없음", "오류", ""] or len(article_data.title) < 5:
                    article_data.title = article.get('title', '제목 정보 없음')
                
                # 제목 + 본문 샘플 조합
                preview = f"[{article['outlet'].upper()}] {article_data.title}\n"
                preview += article_data.main_text[:500]  # 첫 500자만
                
                enriched_articles.append({
                    "original_info": article,
                    "preview": preview
                })
                
                logger.info(f"샘플 수집 ({i+1}/{len(articles_to_process)}): {article['title'][:30]}...")
                
            except Exception as e:
                logger.warning(f"샘플 수집 실패: {e}")
                # 실패해도 제목만이라도 사용
                enriched_articles.append({
                    "original_info": article,
                    "preview": f"[{article['outlet']}] {article['title']}"
                })
        
        if len(enriched_articles) < 3:
            return {
                "전체": {
                    "articles": [a['original_info'] for a in enriched_articles],
                    "summary": "전체 기사"
                }
            }
        
        # ⭐ 2단계: AI에게 본문 기반 그룹핑 요청
        previews_text = "\n\n".join([
            f"{i+1}. {a['preview']}" 
            for i, a in enumerate(enriched_articles)
        ])
        
        # ✅ 개선된 프롬프트: "기타" 사용을 최소화하도록 유도
        grouping_prompt = f"""당신은 뉴스 분석 AI입니다. 아래 기사들을 **내용 기반**으로 그룹핑하세요.

    사용자 질문: "{original_query}"

    **기사 미리보기** (제목 + 본문 첫 500자):

    {previews_text}

    **요구사항**:
    1. 기사 **내용**을 읽고 의미있는 주제별로 분류하세요
    2. 그룹 개수: 2~7개 (유연하게 조정 가능)
    3. 그룹명은 구체적이고 중립적인 한국어 (예: "범죄 단속", "피해자 지원", "정치적 논란")
    4. 모든 기사는 **반드시 어딘가에 속해야 함** - 가장 가까운 주제에 배치
    5. ⚠️ "기타" 그룹은 **정말로 분류 불가능한 경우만** 사용 (전체의 10% 이하 권장)
    6. 비슷한 내용이라면 같은 그룹으로 묶어주세요

    **중요**: 조금이라도 연관성이 있으면 적극적으로 그룹에 포함시키세요. "기타"는 최후의 수단입니다.

    **출력 형식** (JSON만):

    {{
    "groups": [
        {{
        "topic": "범죄 단속",
        "article_numbers": [1, 5, 8, 12],
        "summary": "사기단 검거 및 처벌 관련"
        }},
        {{
        "topic": "피해자 보호",
        "article_numbers": [2, 3, 7],
        "summary": "피해자 지원 대책"
        }},
        {{
        "topic": "국제 협력",
        "article_numbers": [4, 9],
        "summary": "양국 간 공조 및 외교"
        }}
    ]
    }}

    JSON만 출력하세요."""

        try:
            response = self.gemini_model.generate_content(grouping_prompt)
            response_text = response.text.strip()
            
            # JSON 추출
            if '```json' in response_text:
                response_text = response_text.split('```json')[1].split('```')[0].strip()
            
            # JSON 정제
            response_text = re.sub(r'[\r\n\t]+', ' ', response_text)
            response_text = re.sub(r'\s+', ' ', response_text)
            
            last_brace = response_text.rfind('}')
            if last_brace != -1:
                response_text = response_text[:last_brace + 1]
            
            grouping_result = json.loads(response_text)
            
            # ⭐ 3단계: 그룹 구성
            grouped = {}
            assigned_indices = set()
            
            for group in grouping_result.get('groups', []):
                topic = group['topic']
                summary = group.get('summary', '')
                grouped[topic] = {'articles': [], 'summary': summary}
                
                for num in group['article_numbers']:
                    if 0 <= num - 1 < len(enriched_articles):
                        article_info = enriched_articles[num - 1]['original_info']
                        grouped[topic]['articles'].append(article_info)
                        assigned_indices.add(num - 1)
            
            # 누락된 기사 처리
            unassigned = [
                enriched_articles[i]['original_info'] 
                for i in range(len(enriched_articles)) 
                if i not in assigned_indices
            ]
            
            # ✅ 개선: 누락 기사가 있으면 경고 로그
            if unassigned:
                logger.warning(f"⚠️ {len(unassigned)}개 기사가 그룹에 할당되지 않음 → 기타로 이동")
                if "기타" not in grouped:
                    grouped["기타"] = {'articles': [], 'summary': "기타 기사"}
                grouped["기타"]['articles'].extend(unassigned)
            
            # ✅ "기타" 비율 체크
            if "기타" in grouped:
                etc_ratio = len(grouped["기타"]['articles']) / len(enriched_articles)
                if etc_ratio > 0.3:  # 30% 이상이면 경고
                    logger.warning(f"⚠️ 기타 그룹 비율이 {etc_ratio*100:.1f}%로 높습니다. AI 그룹핑 품질 확인 필요")
            
            logger.info(f"✅ 스마트 그룹핑 완료: {list(grouped.keys())}")
            return grouped
            
        except Exception as e:
            logger.error(f"그룹핑 실패: {e}")
            # 폴백
            all_articles = [a['original_info'] for a in enriched_articles]
            return {"전체": {"articles": all_articles, "summary": "전체 기사"}}



    def _generate_comprehensive_analysis(self, articles: List[Dict], query: str) -> Dict[str, Any]:
        """Gemini로 종합 분석 생성 - 동적 프롬프트 버전"""
        
        if not self.gemini_model:
            return { 'summary': 'Gemini API가 초기화되지 않았습니다.' } # 간단하게 반환
        
        # --- 1. 프롬프트 생성을 위한 준비 ---
        
        # 기사 내용 정리
        articles_text = ""
        # 분석 대상 언론사 목록 추출 (중복 제거)
        present_outlets = sorted(list(set(article['outlet'] for article in articles)))
        
        for i, article in enumerate(articles, 1):
            articles_text += f"\n\n--- 기사 {i} [{article['outlet'].upper()}] ---\n"
            articles_text += f"제목: {article['title']}\n"
            articles_text += f"내용: {article['content'][:1500]}...\n"

        # --- 2. 'outlet_comparison' 부분을 동적으로 생성 ---
        # 예: "kbs": "KBS 보도의 고유한 관점...", "sbs": "SBS 보도의 고유한 관점..."
        outlet_comparison_prompt_part = ",\n".join([
            f'            "{outlet}": "{outlet.upper()} 보도의 고유한 관점이나 강조점 요약"'
            for outlet in present_outlets
        ])

        # --- 3. 동적으로 생성된 부분을 포함하여 최종 프롬프트 조립 ---
        prompt = f"""당신은 대한민국 최고의 뉴스 분석가입니다. 수집된 여러 기사를 종합하여 사용자가 사건의 핵심을 '단 5초' 만에 파악할 수 있도록 보고서를 작성해주세요.

        **사용자 질문**: "{query}"

        **분석 대상 언론사**: {', '.join(o.upper() for o in present_outlets)}

        **수집된 기사들**:
        {articles_text}

        ---

        **요구사항**:
        반드시 다음 JSON 형식에 맞춰 답변해주세요. JSON 외의 다른 텍스트는 절대 포함하지 마세요.

        {{
            "summary": [
                "📌 [헤드라인] 사건의 **핵심**을 한 문장으로 요약",
                "→ [원인/배경] 왜 이런 일이 발생했는지에 대한 설명",
                "→ [피해 실태] 구체적으로 어떤 피해가 발생했는지 설명",
                "→ [정부 대응] 현재 정부나 관련 기관이 어떻게 대응하고 있는지 설명",
                "→ [전망/우려] 앞으로 예상되는 문제나 우려 사항"
            ],
            "key_points": [
                "첫 번째 핵심 사실",
                "두 번째 핵심 사실",
                "세 번째 핵심 사실"
            ],
            "controversies": [
                "첫 번째 주요 쟁점 제목|해당 쟁점에 대한 상세 설명입니다.",
                "두 번째 주요 쟁점 제목|두 번째 쟁점에 대한 상세 설명입니다."
            ],
            "outlet_comparison": {{
        {outlet_comparison_prompt_part}
            }},
            "keywords": ["핵심키워드1", "핵심키워드2", "핵심키워드3", "핵심키워드4", "핵심키워드5"]
        }}

        **작성 규칙 (매우 중요!)**:
        1. `summary`: 반드시 5개 항목의 리스트(배열)여야 합니다. 각 항목에서 가장 중요한 단어는 마크다운(**단어**)으로 감싸 강조해주세요.
        2. `controversies`: 반드시 **문자열 리스트(배열)**여야 합니다. 각 문자열은 '제목'과 '설명'을 **파이프(|) 문자 하나로만 구분**해야 합니다.
        - ⭐ 쟁점이 없으면 빈 배열 []을 반환하세요. "해당 없음" 같은 텍스트는 절대 사용하지 마세요.
        3. `outlet_comparison`: 제시된 **모든** 언론사에 대한 분석을 각각 제공해야 합니다.
        """
        
        try:
            response = self.gemini_model.generate_content(prompt)
            response_text = response.text.strip()
            
            # JSON 추출 (```json ... ``` 제거)
            match = re.search(r'```json\s*(\{.*?\})\s*```', response_text, re.DOTALL)
            if match:
                json_text = match.group(1)
            else:
                start = response_text.find('{')
                end = response_text.rfind('}')
                if start != -1 and end != -1:
                    json_text = response_text[start:end+1]
                else:
                    raise json.JSONDecodeError("JSON 객체를 찾을 수 없습니다.", response_text, 0)

            result = json.loads(json_text)
            
            # ⭐⭐⭐ 이 부분을 통째로 교체하세요 ⭐⭐⭐
            # 쟁점 데이터 검증 및 변환
            controversies_raw = result.get('controversies', [])
            valid_controversies = []
            
            if isinstance(controversies_raw, list):
                for item in controversies_raw:
                    # 이미 파이프(|)로 구분된 문자열인 경우
                    if isinstance(item, str) and '|' in item:
                        parts = item.split('|', 1)  # 첫 번째 | 기준으로만 분리
                        if len(parts) == 2 and len(parts[0].strip()) > 2 and len(parts[1].strip()) > 5:
                            valid_controversies.append({
                                'title': parts[0].strip(),
                                'description': parts[1].strip()
                            })
                    
                    # 딕셔너리 형태인 경우 (Gemini가 다른 형식으로 반환했을 때)
                    elif isinstance(item, dict):
                        title = item.get('title', '') or item.get('topic', '') or item.get('name', '')
                        desc = item.get('description', '') or item.get('content', '') or item.get('detail', '')
                        
                        if title and desc and len(title.strip()) > 2 and len(desc.strip()) > 5:
                            valid_controversies.append({
                                'title': title.strip(),
                                'description': desc.strip()
                            })
            
            # 최소 1개는 있어야 함 (기사가 많은데 쟁점이 없을 리 없음)
            if not valid_controversies and len(articles) > 5:
                logger.warning("쟁점이 파싱되지 않음 - 재시도 필요")
                # 폴백: 간단한 쟁점 생성
                valid_controversies.append({
                    'title': '주요 논란점',
                    'description': '기사 분석 결과, 여러 의견이 엇갈리고 있으나 구체적인 쟁점 추출에 실패했습니다.'
                })
            
            result['controversies'] = valid_controversies
            
            logger.info(f"✅ 종합 분석 완료 - 쟁점 {len(valid_controversies)}개 파싱")
            return result
            
        except (json.JSONDecodeError, ValueError) as e:
            logger.error(f"JSON 파싱 실패: {e}")
            logger.debug(f"AI 원본 응답: {response_text[:500]}")
            return {
                'summary': ["AI 응답 파싱에 실패했습니다."],
                'key_points': [], 
                'controversies': [],
                'outlet_comparison': {}, 
                'keywords': []
            }
        except Exception as e:
            logger.error(f"종합 분석 실패: {e}")
            return { 'summary': [f'분석 중 오류 발생: {str(e)}'] }

    def _generate_follow_up_questions(self, analysis: Dict, original_query: str) -> List[str]:
        """꼬리 질문 3개 생성"""
        
        if not self.gemini_model:
            return [
                "이 사건의 배경은 무엇인가요?",
                "앞으로 어떻게 될까요?",
                "다른 나라는 어떤가요?"
            ]
        
        prompt = f"""다음 뉴스 분석 결과를 본 사용자가 추가로 궁금해할 만한 질문 3개를 생성하세요.

    **원래 질문**: "{original_query}"

    **분석 요약**: 
    {analysis.get('summary', '')}

    **요구사항**:
    1. 자연스러운 구어체 질문으로 작성
    2. 분석 결과에서 자연스럽게 이어지는 질문
    3. 각 질문은 한 줄로 끝내기
    4. 번호나 특수문자 없이 질문만 출력
    5. 각 질문은 줄바꿈으로 구분

    예시:
    이 정책이 일반 국민에게는 어떤 영향을 줄까요?
    다른 나라는 이 문제를 어떻게 해결했나요?
    전문가들은 이 상황을 어떻게 평가하나요?"""

        try:
            response = self.gemini_model.generate_content(prompt)
            questions_text = response.text.strip()
            
            # 줄바꿈으로 분리
            questions = [q.strip() for q in questions_text.split('\n') if q.strip()]
            
            # 정확히 3개만 반환
            return questions[:3] if len(questions) >= 3 else questions + [
                "이 사건의 역사적 배경은 무엇인가요?",
                "앞으로 어떻게 전개될까요?",
                "관련된 다른 이슈는 무엇이 있나요?"
            ][:3 - len(questions)]
            
        except Exception as e:
            logger.error(f"꼬리 질문 생성 실패: {e}")
            return [
                "이 사건의 배경은 무엇인가요?",
                "앞으로 어떻게 될까요?",
                "전문가들의 의견은 어떤가요?"
            ]

# ==================== ⭐ 여기까지 추가 ⭐ ====================

    def generate_wordcloud(self, articles_content: List[Dict]) -> str:
        """
        기사들의 내용을 분석하여 워드 클라우드 이미지를 생성하고 Base64로 반환
        (Kiwi 사용 - 환경 충돌 없음)
        """
        try:
            logger.info("워드 클라우드 생성 시작...")
            
            # 1. 모든 기사 본문 합치기
            all_text = " ".join([article['content'] for article in articles_content])
            
            if not all_text or len(all_text) < 50:
                logger.warning("텍스트가 너무 짧아 워드 클라우드를 생성할 수 없습니다")
                return ""
            
            # 2. ⭐ Kiwi로 명사 추출 (정확도 매우 높음)
            from kiwipiepy import Kiwi
            kiwi = Kiwi()
            
            logger.info("Kiwi 형태소 분석 시작...")
            tokens = kiwi.tokenize(all_text)
            
            # 명사/고유명사만 추출
            korean_words = [token.form for token in tokens 
                        if token.tag in ['NNG', 'NNP', 'SL']  # 일반명사, 고유명사, 영어
                        and len(token.form) >= 2]
            
            # 3. 불용어 제거
            stopwords = {
                '이', '가', '을', '를', '은', '는', '에', '에서', '의', '도', '만',
                '기자', '것', '등', '및', '대', '위', '년', '월', '일', '시',
                '통해', '따라', '대한', '관련', '최근', '오늘', '어제', '당시',
                '기사', '보도', '취재', '인터뷰', '밝혔다', '전했다', '말했다',
                '있다', '없다', '하다', '되다', '이다', '아니다', '같다', '많다',
                '앵커', '리포트', '취재', '현장', '영상', '화면', '자막',
            }
            
            filtered_words = [word for word in korean_words 
                            if word not in stopwords and len(word) >= 2]
            
            # 4. 단어 빈도 계산
            from collections import Counter
            word_counts = Counter(filtered_words)
            
            # ⭐ 상위 100개 단어만 사용
            top_words = dict(word_counts.most_common(100))
            
            if not top_words:
                logger.warning("추출된 단어가 없습니다")
                return ""
            
            logger.info(f"추출된 주요 단어 수: {len(top_words)}")
            logger.info(f"상위 10개 단어: {list(top_words.keys())[:10]}")
            
            # 5. 워드 클라우드 생성 (기존 코드 유지)
            import platform
            
            if platform.system() == 'Windows':
                font_path = 'C:/Windows/Fonts/malgun.ttf'
            elif platform.system() == 'Darwin':
                font_path = '/System/Library/Fonts/AppleSDGothicNeo.ttc'
            else:
                font_path = '/usr/share/fonts/truetype/nanum/NanumGothic.ttf'
            
            from wordcloud import WordCloud
            wordcloud = WordCloud(
                font_path=font_path,
                width=800,
                height=400,
                background_color='white',
                colormap='viridis',
                relative_scaling=0.5,
                min_font_size=10,
                max_words=100
            ).generate_from_frequencies(top_words)
            
            # 6. 이미지를 메모리에 저장
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
            
            plt.figure(figsize=(10, 5))
            plt.imshow(wordcloud, interpolation='bilinear')
            plt.axis('off')
            plt.tight_layout(pad=0)
            
            from io import BytesIO
            buffer = BytesIO()
            plt.savefig(buffer, format='png', dpi=100, bbox_inches='tight')
            buffer.seek(0)
            plt.close()
            
            # 7. Base64로 인코딩
            import base64
            image_base64 = base64.b64encode(buffer.read()).decode('utf-8')
            
            logger.info("워드 클라우드 생성 완료")
            return image_base64
            
        except Exception as e:
            logger.error(f"워드 클라우드 생성 실패: {e}")
            import traceback
            traceback.print_exc()
            return ""



    def run_single_article_analysis(self, url: str, media_outlet: str, update_callback=None, thumbnail_url: str = None, enable_ocr: bool = True, enable_whisper: bool = True) -> ArticleData:
        """단일 기사 분석 실행 - 개선된 버전"""
        if update_callback is None:
            update_callback = lambda x: logger.info(x)
            
        scraper = SCRAPER_MAP.get(media_outlet.lower())
        if not scraper:
            raise ValueError(f"지원하지 않는 언론사: {media_outlet}. 지원 언론사: {self.get_supported_outlets()}")

        try:
            # 1단계: 뉴스 콘텐츠 수집
            update_callback("1/4: 뉴스 콘텐츠 수집 중...")
            article_data = scraper.scrape_article_content(url, thumbnail_url=thumbnail_url)
            
            if not article_data.main_text or "찾을 수 없습니다" in article_data.main_text:
                logger.warning("본문 내용이 부족합니다")
            
            # 2단계: 미디어 분석 (OCR) - ⭐ 조건부 실행
            if enable_ocr:
                update_callback("2/4: 이미지 OCR 분석 중...")
                self._process_images_ocr(article_data)
            else:
                update_callback("2/4: 이미지 OCR 건너뜀 (비활성화)")
            
            # 3단계: 미디어 분석 (음성인식) - ⭐ 조건부 실행
            if enable_whisper:
                update_callback("3/4: 동영상 음성인식 중...")
                self._process_videos_whisper(article_data)
            else:
                update_callback("3/4: 동영상 음성인식 건너뜀 (비활성화)")
            
            # 4단계: AI 종합 분석
            update_callback("4/4: AI 종합 분석 중...")
            self._generate_ai_analysis(article_data)
            
            update_callback("분석 완료!")
            return article_data
            
        except Exception as e:
            logger.error(f"기사 분석 중 오류 발생: {e}")
            update_callback(f"분석 실패: {str(e)}")
            raise
    
    def _process_images_ocr(self, article_data: ArticleData):
        """이미지 OCR 처리"""
        if not self.media_processor:
            return
            
        for img_path in article_data.image_paths:
            try:
                if os.path.exists(img_path):
                    ocr_result = self.media_processor.ocr_image(img_path)
                    if ocr_result and ocr_result.strip():
                        article_data.ocr_texts[os.path.basename(img_path)] = ocr_result
                else:
                    logger.warning(f"이미지 파일을 찾을 수 없음: {img_path}")
            except Exception as e:
                logger.error(f"OCR 처리 실패 {img_path}: {e}")
    
    def _process_videos_whisper(self, article_data: ArticleData):
        """동영상 음성인식 처리"""
        if not self.media_processor:
            return
            
        for video_path in article_data.video_paths:
            try:
                if os.path.exists(video_path):
                    whisper_result = self.media_processor.transcribe_video(video_path)
                    if whisper_result and whisper_result.strip():
                        article_data.whisper_texts[os.path.basename(video_path)] = whisper_result
                else:
                    logger.warning(f"동영상 파일을 찾을 수 없음: {video_path}")
            except Exception as e:
                logger.error(f"음성인식 처리 실패 {video_path}: {e}")
    

    def get_news_trends(self, keywords: List[str], start_date: str, end_date: str) -> Dict:
        """네이버 데이터랩 API로 뉴스 트렌드 조회 (완전 개선 버전)"""
        try:
            import requests
            import json
            from datetime import datetime, timedelta
            
            # ⭐ 1단계: 날짜 형식 정규화
            def normalize_date(date_str: str) -> str:
                """모든 날짜 형식을 YYYY-MM-DD로 통일"""
                if not date_str:
                    return None
                
                # 이미 YYYY-MM-DD 형식
                if len(date_str) == 10 and date_str.count('-') == 2:
                    return date_str
                
                # YYYYMMDD 형식
                if len(date_str) == 8 and date_str.isdigit():
                    return f"{date_str[:4]}-{date_str[4:6]}-{date_str[6:]}"
                
                # YYYY.MM.DD 형식
                if '.' in date_str:
                    return date_str.replace('.', '-')
                
                # 기타 형식은 그대로 반환 (에러는 아래에서 처리)
                return date_str
            
            start_date = normalize_date(start_date)
            end_date = normalize_date(end_date)
            
            # ⭐ 2단계: 날짜 유효성 검증
            try:
                start_dt = datetime.strptime(start_date, "%Y-%m-%d")
                end_dt = datetime.strptime(end_date, "%Y-%m-%d")
                
                # 미래 날짜 체크
                today = datetime.now()
                if end_dt > today:
                    end_dt = today
                    end_date = end_dt.strftime("%Y-%m-%d")
                    logger.warning(f"종료일이 미래 → 오늘로 조정: {end_date}")
                
                # 기간 체크 (최대 1년)
                if (end_dt - start_dt).days > 365:
                    start_dt = end_dt - timedelta(days=365)
                    start_date = start_dt.strftime("%Y-%m-%d")
                    logger.warning(f"기간 1년 초과 → 자동 조정: {start_date} ~ {end_date}")
                
                # 최소 기간 체크 (최소 1일)
                if (end_dt - start_dt).days < 1:
                    return {
                        "success": False,
                        "error": "시작일과 종료일은 최소 1일 이상 차이가 나야 합니다"
                    }
            
            except ValueError as e:
                logger.error(f"잘못된 날짜 형식: {start_date}, {end_date}")
                return {
                    "success": False,
                    "error": f"날짜 형식 오류: YYYY-MM-DD 형식으로 입력하세요 (예: 2025-01-01)"
                }
            
            # ⭐ 3단계: 키워드 검증
            if not keywords or len(keywords) == 0:
                return {
                    "success": False,
                    "error": "키워드를 최소 1개 이상 입력하세요"
                }
            
            # 최대 5개까지만 허용
            keywords = keywords[:5]
            
            # ⭐ 4단계: API 요청
            url = "https://openapi.naver.com/v1/datalab/search"
            headers = {
                "X-Naver-Client-Id": "bLgKo7cUjcCk2FQdkocn",
                "X-Naver-Client-Secret": "Gy_hQLNN3q",
                "Content-Type": "application/json"
            }
            
            keyword_groups = []
            for keyword in keywords:
                keyword_groups.append({
                    "groupName": keyword.strip(),
                    "keywords": [keyword.strip()]
                })
            
            body = {
                "startDate": start_date,
                "endDate": end_date,
                "timeUnit": "date",
                "keywordGroups": keyword_groups,
                "device": "",
                "ages": [],
                "gender": ""
            }
            
            logger.info(f"📊 데이터랩 요청: {[k['groupName'] for k in keyword_groups]}, {start_date}~{end_date}")
            
            response = requests.post(url, headers=headers, data=json.dumps(body), timeout=10)
            
            # ⭐ 5단계: 응답 처리
            if response.status_code == 200:
                data = response.json()
                
                if 'results' not in data or len(data['results']) == 0:
                    return {
                        "success": False,
                        "error": "검색 결과가 없습니다. 키워드나 기간을 조정해주세요."
                    }
                
                logger.info(f"✅ 트렌드 데이터 수신: {len(data['results'])}개 키워드")
                
                return {
                    "success": True,
                    "trends": data['results'],
                    "start_date": start_date,
                    "end_date": end_date,
                    "keywords": [k['groupName'] for k in keyword_groups]
                }
            
            else:
                error_text = response.text
                logger.error(f"❌ API 오류 {response.status_code}: {error_text}")
                
                # 상세 에러 메시지
                error_messages = {
                    400: "요청 형식 오류. 날짜와 키워드를 확인하세요.",
                    401: "API 인증 실패. 관리자에게 문의하세요.",
                    429: "요청 한도 초과. 잠시 후 다시 시도하세요.",
                    500: "네이버 서버 오류. 잠시 후 다시 시도하세요."
                }
                
                return {
                    "success": False,
                    "error": error_messages.get(response.status_code, f"API 오류 ({response.status_code})")
                }
        
        except requests.exceptions.Timeout:
            logger.error("⏰ API 타임아웃")
            return {"success": False, "error": "요청 시간 초과. 다시 시도하세요."}
        
        except requests.exceptions.ConnectionError:
            logger.error("🌐 네트워크 오류")
            return {"success": False, "error": "네트워크 연결 오류. 인터넷 연결을 확인하세요."}
        
        except Exception as e:
            logger.error(f"❌ 예상치 못한 오류: {e}")
            import traceback
            traceback.print_exc()
            return {"success": False, "error": f"시스템 오류: {str(e)}"}



    def _generate_ai_analysis(self, article_data: ArticleData):
        """AI 분석 생성 - 안전 필터링 대응 (수정됨)"""
        if not self.gemini_model:
            article_data.gemini_summary = "Gemini API가 초기화되지 않아 AI 분석을 수행할 수 없습니다."
            return
        
        try:
            prompt = self._create_analysis_prompt(article_data)
            response = self.gemini_model.generate_content(prompt)
            
            # ✅ 1단계: 먼저 response.text로 직접 접근 시도 (가장 간단한 방법)
            try:
                article_data.gemini_summary = response.text
                logger.info("AI 분석 정상 완료")
                return
            except ValueError as e:
                # response.text 접근 실패 시 (안전 필터링 등) 아래 로직 진행
                logger.warning(f"response.text 접근 실패: {e}")
            
            # ✅ 2단계: candidates 체크
            if not response.candidates:
                article_data.gemini_summary = "응답 후보가 생성되지 않았습니다.\n\n"
                article_data.gemini_summary += self._create_simple_summary(article_data)
                return
            
            candidate = response.candidates[0]
            
            # ✅ 3단계: finish_reason을 문자열로 변환하여 체크
            finish_reason_str = str(candidate.finish_reason) if hasattr(candidate, 'finish_reason') else 'UNKNOWN'
            logger.info(f"Finish reason: {finish_reason_str}")
            
            # ✅ 4단계: finish_reason 패턴 매칭 (정수/문자열/enum 모두 대응)
            if 'STOP' in finish_reason_str or finish_reason_str == '1':
                # 정상 완료
                try:
                    if hasattr(candidate.content, 'parts') and candidate.content.parts:
                        article_data.gemini_summary = candidate.content.parts[0].text
                        logger.info("정상 분석 완료 (STOP)")
                    else:
                        article_data.gemini_summary = "응답이 생성되었지만 내용을 가져올 수 없습니다."
                except Exception as e:
                    logger.error(f"텍스트 추출 실패: {e}")
                    article_data.gemini_summary = "응답 처리 중 오류 발생"
            
            elif 'SAFETY' in finish_reason_str or finish_reason_str == '2':
                # 안전 필터링
                logger.warning("안전 필터링 발동")
                article_data.gemini_summary = self._handle_safety_filter(article_data)
            
            elif 'RECITATION' in finish_reason_str or finish_reason_str == '3':
                # 저작권 문제
                logger.warning("저작권 문제 감지")
                article_data.gemini_summary = "저작권 문제로 인해 분석을 완료할 수 없습니다.\n\n"
                article_data.gemini_summary += self._create_simple_summary(article_data)
            
            elif 'MAX_TOKENS' in finish_reason_str or 'LENGTH' in finish_reason_str:
                # 토큰 제한
                logger.warning("토큰 제한 도달")
                try:
                    # 불완전하더라도 생성된 내용 사용
                    if hasattr(candidate.content, 'parts') and candidate.content.parts:
                        article_data.gemini_summary = candidate.content.parts[0].text
                        article_data.gemini_summary += "\n\n[참고: 응답이 길이 제한으로 잘렸을 수 있습니다]"
                    else:
                        article_data.gemini_summary = self._create_simple_summary(article_data)
                except:
                    article_data.gemini_summary = self._create_simple_summary(article_data)
            
            else:
                # 기타 알 수 없는 이유
                logger.warning(f"알 수 없는 완료 상태: {finish_reason_str}")
                article_data.gemini_summary = f"알 수 없는 완료 상태 ({finish_reason_str})\n\n"
                article_data.gemini_summary += self._create_simple_summary(article_data)
                
        except Exception as e:
            logger.error(f"Gemini 분석 중 예외 발생: {e}")
            import traceback
            traceback.print_exc()
            article_data.gemini_summary = f"AI 분석 중 오류 발생: {str(e)}\n\n"
            article_data.gemini_summary += self._create_simple_summary(article_data)

    def _handle_safety_filter(self, article_data: ArticleData) -> str:
        """안전 필터링 발생시 대체 분석"""
        return f"""📋 기본 분석 보고서 (AI 안전 필터링으로 인한 대체 분석)

    🎯 기사 개요
    • 제목: {article_data.title}
    • 본문 길이: {len(article_data.main_text)}자
    • 이미지: {len(article_data.image_paths)}개
    • 동영상: {len(article_data.video_paths)}개

    📝 내용 요약
    {self._create_simple_summary(article_data)}

    💡 참고사항
    AI 안전 필터링으로 인해 상세 분석을 제공할 수 없습니다. 
    기사 내용에 민감한 주제가 포함되어 있을 수 있습니다."""

    def _create_simple_summary(self, article_data: ArticleData) -> str:
        """간단한 요약 생성 (AI 없이)"""
        text = article_data.main_text
        if not text or len(text) < 50:
            return "본문 내용이 충분하지 않아 요약을 생성할 수 없습니다."
        
        # 간단한 키워드 기반 요약
        sentences = [s.strip() for s in text.split('.') if len(s.strip()) > 20]
        
        # 처음 3문장 또는 200자까지만 요약으로 사용
        summary_sentences = sentences[:3]
        summary = '. '.join(summary_sentences)
        
        if len(summary) > 200:
            summary = summary[:200] + "..."
        
        return summary

    def _create_analysis_prompt(self, data: ArticleData) -> str:
        """Gemini용 분석 프롬프트 - 단순화 버전"""
        
        # OCR, Whisper 텍스트 정리 (기존 로직 유지)
        ocr_content = ""
        if data.ocr_texts:
            ocr_items = [f"- {fn}: {txt.strip()}" for fn, txt in data.ocr_texts.items() if txt.strip()]
            ocr_content = "\n".join(ocr_items) if ocr_items else "No image text extracted"
        else:
            ocr_content = "No image text extracted"
        
        whisper_content = ""
        if data.whisper_texts:
            whisper_items = [f"- {fn}: {txt.strip()}" for fn, txt in data.whisper_texts.items() if txt.strip()]
            whisper_content = "\n".join(whisper_items) if whisper_items else "No video transcript available"
        else:
            whisper_content = "No video transcript available"
        
        # ✅ 테스트 코드와 동일한 단순한 구조
        prompt = f"""[OBJECTIVE]
    Analyze the following Korean news article. Extract factual information and provide structured analysis.

    [INPUT DATA]
    - Article Title: {data.title}
    - URL: {data.url}
    - Collection Time: {data.scraped_at}

    - Main Body Text:
    ---
    {data.main_text}
    ---

    - Image OCR Results:
    {ocr_content}

    - Video Transcript:
    {whisper_content}

    [REQUESTED OUTPUT FORMAT]
    Provide analysis in the following structure (in Korean):

    ## 핵심 내용 요약
    [2-3 sentences summarizing the main topic]

    ## 주요 사실
    - [Key fact 1]
    - [Key fact 2]
    - [Key fact 3]

    ## 배경 및 맥락
    [Brief background context]

    ## 예상 영향
    - 단기: [Short-term implications]
    - 장기: [Long-term implications]

    ## 멀티미디어 분석
    [If OCR or transcript data exists, explain how they relate to the main text]

    Keep the analysis between 800-1200 characters."""
        
        return prompt

    def run_batch_analysis(self, media_outlet: str, max_articles: int = 5, update_callback=None) -> List[ArticleData]:
        """배치 분석 실행"""
        if update_callback is None:
            update_callback = lambda x: logger.info(x)
        
        results = []
        
        try:
            # 뉴스 목록 가져오기
            update_callback(f"{media_outlet}에서 뉴스 목록 가져오는 중...")
            articles = self.get_latest_news_list(media_outlet, max_articles)
            
            if not articles:
                update_callback("분석할 뉴스가 없습니다.")
                return results
            
            update_callback(f"{len(articles)}개 기사 분석 시작...")
            
            for i, article in enumerate(articles, 1):
                try:
                    update_callback(f"[{i}/{len(articles)}] {article['title'][:50]}... 분석 중")
                    result = self.run_single_article_analysis(
                        article['url'], 
                        media_outlet, 
                        lambda msg: update_callback(f"  └ {msg}")
                    )
                    results.append(result)
                    time.sleep(2)  # 서버 부하 방지
                except Exception as e:
                    logger.error(f"기사 분석 실패: {article['url']}, {e}")
                    update_callback(f"  └ 실패: {str(e)}")
                    continue
            
            update_callback(f"배치 분석 완료: {len(results)}/{len(articles)}개 성공")
            return results
            
        except Exception as e:
            logger.error(f"배치 분석 실패: {e}")
            update_callback(f"배치 분석 실패: {str(e)}")
            return results
    
    def save_analysis_results(self, results: List[ArticleData], filename: str = None) -> str:
        """분석 결과 저장"""
        if not filename:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"news_analysis_{timestamp}.json"
        
        try:
            # JSON 직렬화 가능한 형태로 변환
            serializable_results = []
            for result in results:
                result_dict = {
                    'url': result.url,
                    'title': result.title,
                    'main_text': result.main_text,
                    'image_paths': result.image_paths,
                    'video_paths': result.video_paths,
                    'ocr_texts': result.ocr_texts,
                    'whisper_texts': result.whisper_texts,
                    'gemini_summary': result.gemini_summary,
                    'source_url': result.source_url,
                    'scraped_at': result.scraped_at
                }
                serializable_results.append(result_dict)
            
            with open(filename, 'w', encoding='utf-8') as f:
                json.dump(serializable_results, f, ensure_ascii=False, indent=2)
            
            logger.info(f"분석 결과 저장 완료: {filename}")
            return filename
            
        except Exception as e:
            logger.error(f"결과 저장 실패: {e}")
            raise

    def load_analysis_results(self, filename: str) -> List[ArticleData]:
        """저장된 분석 결과 불러오기"""
        try:
            with open(filename, 'r', encoding='utf-8') as f:
                data = json.load(f)
            
            results = []
            for item in data:
                article_data = ArticleData(
                    url=item['url'],
                    title=item['title'],
                    main_text=item['main_text'],
                    image_paths=item.get('image_paths', []),
                    video_paths=item.get('video_paths', []),
                    ocr_texts=item.get('ocr_texts', {}),
                    whisper_texts=item.get('whisper_texts', {}),
                    gemini_summary=item.get('gemini_summary', ''),
                    source_url=item.get('source_url', ''),
                    scraped_at=item.get('scraped_at', '')
                )
                results.append(article_data)
            
            logger.info(f"분석 결과 불러오기 완료: {filename}, {len(results)}개 기사")
            return results
            
        except Exception as e:
            logger.error(f"결과 불러오기 실패: {e}")
            raise

    def generate_summary_report(self, results: List[ArticleData]) -> str:
        """종합 보고서 생성"""
        if not results:
            return "분석된 기사가 없습니다."
        
        if not self.gemini_model:
            return "Gemini API가 초기화되지 않아 종합 보고서를 생성할 수 없습니다."
        
        try:
            # 기사들의 핵심 정보 추출
            articles_summary = []
            for i, result in enumerate(results, 1):
                summary = f"{i}. {result.title}\n"
                summary += f"   - URL: {result.url}\n"
                summary += f"   - 분석: {result.gemini_summary[:200]}...\n"
                articles_summary.append(summary)
            
            prompt = f"""다음은 {len(results)}개의 뉴스 기사에 대한 개별 분석 결과입니다.
이를 바탕으로 전체적인 뉴스 트렌드와 패턴을 분석한 종합 보고서를 작성해주세요.

**개별 기사 분석 결과:**
{chr(10).join(articles_summary)}

**종합 보고서 작성 요구사항:**
1. 주요 뉴스 트렌드 식별
2. 공통 주제나 연관성 분석  
3. 사회적 이슈의 우선순위
4. 향후 전망 및 예측
5. 시사점 및 제언

800-1000자 분량으로 작성해주세요."""

            response = self.gemini_model.generate_content(prompt)
            return response.text
            
        except Exception as e:
            logger.error(f"종합 보고서 생성 실패: {e}")
            return f"종합 보고서 생성 실패: {str(e)}"




class MediaProcessor:
    """미디어 처리 클래스 (OCR, 음성인식 등)"""
    
    def __init__(self):
        self.setup_done = False
        self._setup_processors()
    
    def _setup_processors(self):
        """프로세서 설정"""
        try:
            # OCR 설정 (예: easyocr, tesseract 등)
            # 실제 구현시 필요한 라이브러리 임포트
            self.setup_done = True
            logger.info("MediaProcessor 초기화 완료")
        except Exception as e:
            logger.warning(f"MediaProcessor 초기화 실패: {e}")
    
    def ocr_image(self, image_path: str) -> str:
        """이미지 OCR 처리"""
        if not self.setup_done:
            return ""
        
        try:
            # 실제 OCR 구현
            # 예: easyocr, tesseract 등 사용
            logger.info(f"OCR 처리: {image_path}")
            return "OCR 결과 예시 텍스트"
        except Exception as e:
            logger.error(f"OCR 처리 실패: {e}")
            return ""
    
    def transcribe_video(self, video_path: str) -> str:
        """동영상 음성인식 처리"""
        if not self.setup_done:
            return ""
        
        try:
            # 실제 음성인식 구현
            # 예: whisper, speech_recognition 등 사용
            logger.info(f"음성인식 처리: {video_path}")
            return "음성인식 결과 예시 텍스트"
        except Exception as e:
            logger.error(f"음성인식 처리 실패: {e}")
            return ""


def main():
    """메인 실행 함수"""
    print("=== 뉴스 분석 엔진 ===")
    
    # 미디어 프로세서 초기화
    media_processor = MediaProcessor()
    
    # 분석 엔진 초기화
    analyzer = AnalysisEngine(media_processor)
    
    print(f"지원 언론사: {', '.join(analyzer.get_supported_outlets())}")
    
    while True:
        print("\n=== 메뉴 ===")
        print("1. 단일 기사 분석")
        print("2. 배치 분석 (여러 기사)")
        print("3. 저장된 결과 불러오기")
        print("4. 종합 보고서 생성")
        print("5. 종료")
        
        choice = input("\n선택하세요 (1-5): ").strip()
        
        try:
            if choice == '1':
                # 단일 기사 분석
                url = input("분석할 기사 URL을 입력하세요: ").strip()
                outlet = input("언론사를 입력하세요 (kbs/naver/yonhap): ").strip().lower()
                
                if outlet not in analyzer.get_supported_outlets():
                    print(f"지원하지 않는 언론사입니다. 지원: {analyzer.get_supported_outlets()}")
                    continue
                
                def progress_callback(msg):
                    print(f"  진행상황: {msg}")
                
                result = analyzer.run_single_article_analysis(url, outlet, progress_callback)
                
                print(f"\n=== 분석 결과 ===")
                print(f"제목: {result.title}")
                print(f"본문 길이: {len(result.main_text)}자")
                print(f"이미지: {len(result.image_paths)}개")
                print(f"동영상: {len(result.video_paths)}개")
                print(f"\nAI 분석 결과:\n{result.gemini_summary}")
                
                # 결과 저장 옵션
                save_choice = input("\n결과를 저장하시겠습니까? (y/n): ").strip().lower()
                if save_choice == 'y':
                    filename = analyzer.save_analysis_results([result])
                    print(f"저장 완료: {filename}")
            
            elif choice == '2':
                # 배치 분석
                outlet = input("언론사를 입력하세요 (kbs/naver/yonhap): ").strip().lower()
                max_count = int(input("분석할 기사 수를 입력하세요 (기본값: 5): ").strip() or "5")
                
                if outlet not in analyzer.get_supported_outlets():
                    print(f"지원하지 않는 언론사입니다. 지원: {analyzer.get_supported_outlets()}")
                    continue
                
                def batch_callback(msg):
                    print(f"배치 진행: {msg}")
                
                results = analyzer.run_batch_analysis(outlet, max_count, batch_callback)
                
                print(f"\n=== 배치 분석 완료 ===")
                print(f"성공적으로 분석된 기사: {len(results)}개")
                
                for i, result in enumerate(results, 1):
                    print(f"{i}. {result.title[:50]}...")
                
                # 결과 저장
                if results:
                    filename = analyzer.save_analysis_results(results)
                    print(f"결과 저장 완료: {filename}")
            
            elif choice == '3':
                # 저장된 결과 불러오기
                filename = input("불러올 파일명을 입력하세요: ").strip()
                
                try:
                    results = analyzer.load_analysis_results(filename)
                    print(f"\n=== 불러온 결과 ===")
                    print(f"기사 수: {len(results)}개")
                    
                    for i, result in enumerate(results, 1):
                        print(f"{i}. {result.title}")
                        print(f"   분석 시간: {result.scraped_at}")
                        print(f"   AI 분석: {result.gemini_summary[:100]}...")
                        print()
                        
                except Exception as e:
                    print(f"파일 불러오기 실패: {e}")
            
            elif choice == '4':
                # 종합 보고서 생성
                filename = input("분석 결과 파일명을 입력하세요: ").strip()
                
                try:
                    results = analyzer.load_analysis_results(filename)
                    
                    print("종합 보고서 생성 중...")
                    summary_report = analyzer.generate_summary_report(results)
                    
                    print(f"\n=== 종합 보고서 ===")
                    print(summary_report)
                    
                    # 보고서 저장
                    report_filename = f"summary_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
                    with open(report_filename, 'w', encoding='utf-8') as f:
                        f.write(f"뉴스 분석 종합 보고서\n")
                        f.write(f"생성 시간: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                        f.write(f"분석 대상: {len(results)}개 기사\n")
                        f.write("="*50 + "\n\n")
                        f.write(summary_report)
                    
                    print(f"\n종합 보고서 저장: {report_filename}")
                    
                except Exception as e:
                    print(f"종합 보고서 생성 실패: {e}")
            
            elif choice == '5':
                print("프로그램을 종료합니다.")
                break
            
            else:
                print("잘못된 선택입니다. 1-5 사이의 숫자를 입력하세요.")
                
        except KeyboardInterrupt:
            print("\n\n사용자에 의해 중단되었습니다.")
            break
        except Exception as e:
            print(f"오류 발생: {e}")
            continue





if __name__ == "__main__":
    main()