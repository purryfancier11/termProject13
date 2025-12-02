# 📁 analytics/statistics_analyzer.py

import logging
import re
from collections import Counter
from datetime import datetime
from typing import List, Dict
from kiwipiepy import Kiwi  # ⭐ 추가

logger = logging.getLogger(__name__)

class StatisticsAnalyzer:
    """뉴스 데이터 통계 분석을 담당하는 클래스"""

    def __init__(self):
        """Kiwi 형태소 분석기 초기화 (자동 명사 추출)"""
        try:
            self.kiwi = Kiwi()
            logger.info("✅ Kiwi 형태소 분석기 초기화 완료 (Java 불필요)")
        except Exception as e:
            logger.error(f"Kiwi 초기화 실패: {e}")
            self.kiwi = None

    def _get_stopwords(self) -> set:
        """한국어 불용어 사전"""
        return {
            # 기본 조사
            '이', '가', '을', '를', '은', '는', '에', '에서', '의', '도', '만',
            '과', '와', '로', '으로', '부터', '까지', '에게', '한테',
            
            # 뉴스 상투어
            '기자', '것', '등', '및', '대', '위', '년', '월', '일', '시', '분',
            '통해', '따라', '대한', '관련', '최근', '오늘', '어제', '당시',
            '기사', '보도', '취재', '인터뷰', '밝혔다', '전했다', '말했다',
            
            # 일반 불용어
            '있다', '없다', '하다', '되다', '이다', '아니다', '같다', '많다',
            '있는', '없는', '하는', '되는', '이는', '같은', '크다', '작다',
            
            # YTN/방송 용어
            '앵커', '리포트', '취재', '현장', '영상', '화면', '자막', '설명',
            '겁니다', '습니다', '합니다', '됩니다', '입니다',
            
            # 기타
            '때문', '만큼', '인해', '의해', '위해', '해서', '되어', '있어',
            '이런', '저런', '그런', '어떤', '어느', '무슨', '모든', '여러',
        }

    def calculate_outlet_stats(self, articles_by_outlet: Dict[str, List[Dict]]) -> Dict[str, Dict]:
        """언론사별 통계 계산"""
        stats = {}
        total = sum(len(articles) for articles in articles_by_outlet.values())
        
        for outlet, articles in articles_by_outlet.items():
            count = len(articles)
            stats[outlet] = {
                'total_count': count,
                'percentage': round((count / total * 100) if total > 0 else 0, 1)
            }
        
        return stats
    
    

   

    def calculate_outlet_keywords(self, all_articles: List[Dict]) -> Dict[str, List[str]]:
        """⭐ Kiwi로 언론사별 핵심 키워드 자동 추출"""
        
        if not self.kiwi:
            logger.warning("Kiwi 초기화 안됨 - 정규식 폴백")
            return self._calculate_outlet_keywords_fallback(all_articles)
        
        outlet_keywords = {}
        
        # 언론사별로 텍스트 합치기
        outlet_texts = {}
        for article in all_articles:
            outlet = article.get('outlet', 'unknown')
            if outlet not in outlet_texts:
                outlet_texts[outlet] = ""
            outlet_texts[outlet] += article.get('title', '') + " " + article.get('content', '')
        
        # 언론사별 키워드 추출
        for outlet, text in outlet_texts.items():
            # ⭐ Kiwi로 명사 자동 추출
            tokens = self.kiwi.tokenize(text)
            words = []
            
            for token in tokens:
                # NNG(일반명사), NNP(고유명사), SL(외국어)
                if token.tag in ['NNG', 'NNP', 'SL'] and len(token.form) >= 2:
                    if token.form not in self._get_stopwords():
                        words.append(token.form)
            
            counts = Counter(words)
            top_5 = [kw for kw, _ in counts.most_common(5)]
            
            outlet_keywords[outlet] = top_5
        
        return outlet_keywords

    def _calculate_outlet_keywords_fallback(self, all_articles: List[Dict]) -> Dict[str, List[str]]:
        """정규식 폴백"""
        outlet_keywords = {}
        stopwords = self._get_stopwords()
        
        outlet_texts = {}
        for article in all_articles:
            outlet = article.get('outlet', 'unknown')
            if outlet not in outlet_texts:
                outlet_texts[outlet] = ""
            outlet_texts[outlet] += article.get('title', '') + " " + article.get('content', '')
        
        for outlet, text in outlet_texts.items():
            words = re.findall(r'[가-힣]{2,6}', text)
            filtered = [w for w in words if w not in stopwords and len(w) >= 2]
            
            counts = Counter(filtered)
            top_5 = [kw for kw, _ in counts.most_common(5)]
            
            outlet_keywords[outlet] = top_5
        
        return outlet_keywords

    def calculate_outlet_bias(self, all_articles: List[Dict]) -> Dict[str, Dict]:
        """언론사별 보도 경향 분석"""
        
        bias_keywords = {
            '정부': ['정부', '대통령', '장관', '정책', '대책', '발표'],
            '피해자': ['피해자', '피해', '고통', '지원', '보상', '구제'],
            '가해자': ['가해자', '범죄자', '사기단', '검거', '처벌', '구속'],
            '사회비판': ['문제', '우려', '비판', '논란', '부실', '실패']
        }
        
        outlet_scores = {}
        
        for article in all_articles:
            outlet = article.get('outlet', 'unknown')
            content = article.get('title', '') + ' ' + article.get('content', '')[:1000]
            
            if outlet not in outlet_scores:
                outlet_scores[outlet] = {key: 0 for key in bias_keywords.keys()}
            
            for category, keywords in bias_keywords.items():
                for keyword in keywords:
                    outlet_scores[outlet][category] += content.count(keyword)
        
        # 정규화
        for outlet, scores in outlet_scores.items():
            total = sum(scores.values())
            if total > 0:
                for key in scores:
                    outlet_scores[outlet][key] = round((scores[key] / total) * 100, 1)
        
        return outlet_scores

    

    def calculate_keyword_frequency(self, all_articles_content: list) -> Dict[str, int]:
        """⭐ Kiwi로 자동 키워드 빈도 분석"""
        
        if not self.kiwi:
            logger.warning("Kiwi 초기화 안됨 - 정규식 폴백")
            return self._calculate_keyword_frequency_fallback(all_articles_content)
        
        all_text = ' '.join([article.get('content', '') for article in all_articles_content])
        
        if not all_text or len(all_text) < 50:
            logger.warning("분석할 텍스트가 너무 짧습니다")
            return {}
        
        # ⭐ Kiwi로 자동 명사 추출
        logger.info("Kiwi 형태소 분석 시작...")
        tokens = self.kiwi.tokenize(all_text)
        
        keywords = []
        for token in tokens:
            if token.tag in ['NNG', 'NNP', 'SL']:  # 일반명사, 고유명사, 영어
                word = token.form
                if len(word) >= 2 and word not in self._get_stopwords():
                    keywords.append(word)
        
        keyword_counts = Counter(keywords)
        
        logger.info(f"✅ 키워드 추출 완료: 총 {len(keyword_counts)}개, 상위 10개: {list(keyword_counts.most_common(10))}")
        
        return dict(keyword_counts.most_common(30))

    def _calculate_keyword_frequency_fallback(self, all_articles_content: list) -> Dict[str, int]:
        """정규식 폴백"""
        all_text = ' '.join([article.get('content', '') for article in all_articles_content])
        
        if not all_text or len(all_text) < 50:
            return {}
        
        korean_words = re.findall(r'[가-힣]{2,6}', all_text)
        filtered_words = [w for w in korean_words if w not in self._get_stopwords() and len(w) >= 2]
        
        keyword_counts = Counter(filtered_words)
        
        logger.info(f"키워드 추출 완료 (정규식): {len(keyword_counts)}개")
        
        return dict(keyword_counts.most_common(30))

    # ⭐⭐⭐ 의미있는 통계 함수들 추가 ⭐⭐⭐

    def analyze_outlet_frames(self, all_articles: List[Dict]) -> Dict[str, Dict]:
        """언론사별 보도 프레임 분석 (정부/피해자/가해자/사회비판)"""
        
        frame_keywords = {
            '정부 대응': ['정부', '대통령', '장관', '정책', '대책', '발표'],
            '피해자 지원': ['피해자', '피해', '고통', '지원', '보상', '구제'],
            '가해자 처벌': ['가해자', '범죄자', '사기단', '검거', '처벌', '구속'],
            '사회 문제': ['문제', '우려', '비판', '논란', '부실', '실패']
        }
        
        outlet_scores = {}
        
        for article in all_articles:
            outlet = article.get('outlet', 'unknown')
            content = article.get('title', '') + ' ' + article.get('content', '')[:1000]
            
            if outlet not in outlet_scores:
                outlet_scores[outlet] = {key: 0 for key in frame_keywords.keys()}
            
            for frame, keywords in frame_keywords.items():
                for keyword in keywords:
                    outlet_scores[outlet][frame] += content.count(keyword)
        
        # 정규화 (0~100)
        for outlet, scores in outlet_scores.items():
            total = sum(scores.values())
            if total > 0:
                for key in scores:
                    outlet_scores[outlet][key] = round((scores[key] / total) * 100, 1)
        
        return outlet_scores

    def analyze_sentiment_distribution(self, all_articles: List[Dict]) -> Dict[str, any]:
        """감정 분석 (긍정/중립/부정) + 근거 요약"""
        
        positive_kw = ['성공', '증가', '개선', '발전', '성과', '호조', '긍정', '효과']
        negative_kw = ['실패', '감소', '악화', '문제', '우려', '비판', '피해', '논란']
        
        pos = neg = 0
        for article in all_articles:
            content = article.get('content', '')
            pos += sum(content.count(kw) for kw in positive_kw)
            neg += sum(content.count(kw) for kw in negative_kw)
        
        total = pos + neg
        
        if total == 0:
            dist = {'긍정적': 33.3, '중립적': 33.4, '부정적': 33.3}
            rationale = "감정 키워드가 충분하지 않아 중립적 분석"
        else:
            pos_pct = round((pos / total) * 100, 1)
            neg_pct = round((neg / total) * 100, 1)
            neutral_pct = round(100 - pos_pct - neg_pct, 1)
            
            dist = {
                '긍정적': pos_pct,
                '중립적': neutral_pct,
                '부정적': neg_pct
            }
            
            if pos_pct > 50:
                rationale = "전반적으로 긍정적 보도 우세 (개선/성과 강조)"
            elif neg_pct > 50:
                rationale = "전반적으로 부정적 보도 우세 (문제/우려 강조)"
            else:
                rationale = "긍정과 부정이 혼재된 균형적 보도"
        
        return {
            "distribution": dist,
            "rationale": rationale
        }

    def extract_controversy_structure(self, all_articles: List[Dict]) -> Dict[str, List[str]]:
        """찬반 논쟁 구조 추출 (간단한 키워드 기반)"""
        
        pro_keywords = ['찬성', '지지', '긍정', '효과', '개선', '성공']
        con_keywords = ['반대', '비판', '우려', '문제', '실패', '논란']
        
        pro_sentences = []
        con_sentences = []
        
        for article in all_articles:
            content = article.get('content', '')
            sentences = content.split('.')[:10]  # 앞 10문장만
            
            for sent in sentences:
                sent = sent.strip()
                if len(sent) < 20:
                    continue
                
                if any(kw in sent for kw in pro_keywords):
                    pro_sentences.append(sent[:100])
                elif any(kw in sent for kw in con_keywords):
                    con_sentences.append(sent[:100])
        
        return {
            '찬성/긍정 의견': pro_sentences[:5],
            '반대/비판 의견': con_sentences[:5]
        }

    


    def calculate_sentiment_distribution(self, articles: List[Dict]) -> Dict[str, float]:
        """긍정/부정 표현 비율 분석"""
        positive_keywords = ['성공', '증가', '개선', '발전', '긍정', '성과', '효과', '호조']
        negative_keywords = ['실패', '감소', '악화', '문제', '우려', '비판', '피해', '논란']
        
        pos_count = 0
        neg_count = 0
        
        for article in articles:
            content = article.get('content', '')
            pos_count += sum(content.count(kw) for kw in positive_keywords)
            neg_count += sum(content.count(kw) for kw in negative_keywords)
        
        total = pos_count + neg_count
        if total == 0:
            return {'긍정적': 50.0, '부정적': 50.0}
        
        return {
            '긍정적': round((pos_count / total) * 100, 1),
            '부정적': round((neg_count / total) * 100, 1)
        }

    def calculate_issue_evolution(self, articles: List[Dict]) -> Dict[str, List[str]]:
        """⭐ Kiwi로 시간 순서대로 이슈 변화 추적"""
        
        if not self.kiwi:
            return {'초기': ['분석불가'], '중기': ['분석불가'], '후기': ['분석불가']}
        
        sorted_articles = sorted(articles, key=lambda x: x.get('date', ''))
        
        total = len(sorted_articles)
        early = sorted_articles[:total//3]
        mid = sorted_articles[total//3:2*total//3]
        late = sorted_articles[2*total//3:]
        
        def extract_top_keywords(article_list):
            text = ' '.join([a.get('content', '')[:500] for a in article_list])
            tokens = self.kiwi.tokenize(text)
            words = []
            
            for token in tokens:
                if token.tag in ['NNG', 'NNP'] and len(token.form) >= 2:
                    if token.form not in self._get_stopwords():
                        words.append(token.form)
            
            return [kw for kw, _ in Counter(words).most_common(3)]
        
        return {
            '초기 (1/3)': extract_top_keywords(early),
            '중기 (2/3)': extract_top_keywords(mid),
            '후기 (3/3)': extract_top_keywords(late)
        }
    