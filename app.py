# app.py
from flask import Flask, render_template, request, jsonify, send_from_directory
import threading
import os
import logging
from media_processor import MediaProcessor
from dataclasses import asdict
from db_handler import db_handler
from datetime import datetime
from analyzer_engine import AnalysisEngine, SCRAPER_MAP  # ⭐ 여기에 SCRAPER_MAP 추가

# ⭐⭐⭐ 대화 히스토리 저장소 추가 ⭐⭐⭐
conversation_history = {}  # {session_id: [{"role": "user", "content": "..."}, ...]}

def get_or_create_session():
    """세션 ID 생성/가져오기"""
    from flask import session
    if 'session_id' not in session:
        import uuid
        session['session_id'] = str(uuid.uuid4())
    return session['session_id']

logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config['SEND_FILE_MAX_AGE_DEFAULT'] = 0

app.secret_key = '!@#$MySuP3rS3cRetK3y$%^&'  # ⭐ 세션용

media_processor = MediaProcessor()
analysis_engine = AnalysisEngine(media_processor)

analysis_job = {
    "is_running": False,
    "progress": [],
    "result": None,
    "thread": None
}

def analysis_worker(url, media, thumbnail_url=None, enable_ocr=True, enable_whisper=True):  # ⭐ 파라미터 추가
    def update_status(message):
        analysis_job["progress"].append(message)
        print(message)
    
    try:
        # 분석 전 다운로드 폴더 정리
        for f in os.listdir('downloads'): 
            os.remove(os.path.join('downloads', f))
        
        # ⭐ 옵션 전달
        result_obj = analysis_engine.run_single_article_analysis(
            url, media, update_status, 
            thumbnail_url=thumbnail_url,
            enable_ocr=enable_ocr,          # ⭐ 추가
            enable_whisper=enable_whisper   # ⭐ 추가
        )
        analysis_job["result"] = asdict(result_obj)
    except Exception as e:
        analysis_job["result"] = {"error": str(e)}
        print(f"분석 작업 오류: {e}")
    finally:
        analysis_job["is_running"] = False


@app.route('/')
def index():
    return render_template('index.html')

@app.route('/get-news-list', methods=['POST'])
def get_news_list():
    """사이드바용 최신 뉴스 (언론사별)"""
    media = request.json.get('media')
    try:
        from scrapers.naver_api_scraper import naver_scraper
        
        # ⭐ 파라미터 수정: press_filter 제거, outlets 사용
        articles = naver_scraper.search_articles(
            query="뉴스",  # 빈 쿼리 = 최신 뉴스
            outlets=[media.upper()],  # ⭐ press_filter 대신 outlets
            max_articles=10
        )
        
        return jsonify({"articles": articles})
    except Exception as e:
        logger.error(f"뉴스 목록 가져오기 실패: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/start-analysis', methods=['POST'])
def start_analysis():
    if analysis_job["is_running"]:
        return jsonify({"error": "이미 분석이 진행 중입니다."}), 400

    url = request.json.get('url')
    media = request.json.get('media')
    thumbnail_url = request.json.get('thumbnail_url')
    enable_ocr = request.json.get('enable_ocr', True)         # ⭐ 추가
    enable_whisper = request.json.get('enable_whisper', True) # ⭐ 추가

    if not url or not media:
        return jsonify({"error": "URL과 언론사 정보가 필요합니다."}), 400

    analysis_job.update({"is_running": True, "progress": [], "result": None})

    # ⭐ 옵션 전달
    thread = threading.Thread(
        target=analysis_worker, 
        args=(url, media, thumbnail_url, enable_ocr, enable_whisper)  # ⭐ 5개 인자
    )
    thread.start()
    analysis_job["thread"] = thread
    
    return jsonify({"message": "분석을 시작했습니다."})

@app.route('/get-status')
def get_status():
    return jsonify({
        "is_running": analysis_job["is_running"],
        "progress": analysis_job["progress"],
        "result": analysis_job["result"]
    })

@app.route('/search-news', methods=['POST'])
def search_news():
    """키워드/날짜로 뉴스 검색"""
    data = request.json
    media = data.get('media', 'kbs')
    query = data.get('query')  # 키워드 (선택)
    # ⭐ 프론트엔드와 파라미터 이름 일치시킴 (카멜케이스)
    start_date = data.get('startDate')  # YYYYMMDD (선택)
    end_date = data.get('endDate')  # YYYYMMDD (선택)
    max_articles = data.get('max_articles', 20)
    
    try:
        # KbsScraper 가져오기
        from analyzer_engine import SCRAPER_MAP
        scraper = SCRAPER_MAP.get(media.lower())
        
        if not scraper:
            return jsonify({"error": f"지원하지 않는 언론사: {media}"}), 400
        
        # 검색 실행
        articles = scraper.search_articles(
            query=query if query else None,
            start_date=start_date if start_date else None,
            end_date=end_date if end_date else None,
            max_articles=max_articles
        )
        
        return jsonify({"articles": articles, "count": len(articles)})
        
    except Exception as e:
        logger.error(f"검색 실패: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/downloads/<filename>')
def downloaded_file(filename):
    return send_from_directory('downloads', filename)


# ⭐⭐⭐ 이 API 엔드포인트를 통째로 새로 추가하세요! ⭐⭐⭐
@app.route('/get-dashboard-data', methods=['GET'])
def get_dashboard_data():
    """3단 대시보드에 필요한 데이터를 제공합니다."""
    try:
        

        from scrapers.naver_api_scraper import naver_scraper

        # 1. 최신 헤드라인 가져오기 (50개로 넉넉하게)
        latest_articles = naver_scraper.search_articles(query="뉴스", max_articles=50)

        if not latest_articles:
            return jsonify({
                "trending_keywords": [],
                "latest_headlines": []
            })

        # 2. 실시간 급상승 키워드 추출
        # analyzer_engine의 헬퍼 함수 사용
        trending_keywords = analysis_engine.extract_keywords_from_titles(latest_articles, top_n=10)

        # 3. 주요 헤드라인 5개 선택
        latest_headlines = latest_articles[:5]

        return jsonify({
            "success": True,
            "trending_keywords": trending_keywords,
            "latest_headlines": latest_headlines
        })

    except Exception as e:
        logger.error(f"대시보드 데이터 생성 실패: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/natural-search', methods=['POST'])
def natural_search():
    """자연어 질문으로 뉴스 검색 및 종합 분석 (완전 간소화)"""
    
    data = request.json
    user_query = data.get('query', '').strip()
    
    enable_ocr = data.get('enable_ocr', False)
    enable_whisper = data.get('enable_whisper', False)

    analyze_all = data.get('analyze_all', False)
    selected_topic = data.get('selected_topic')
    grouped_articles_data = data.get('grouped_articles')
    
    if not user_query:
        return jsonify({"error": "질문을 입력해주세요."}), 400
    
    try:
        # ⭐⭐⭐ Case 1: 전체 주제 종합 분석
        if analyze_all and grouped_articles_data:
            logger.info(f"전체 주제 종합 분석 시작: {user_query}")

            # 1. 분석할 모든 기사 메타데이터를 하나의 리스트로 만듭니다.
            all_articles_meta = []
            for topic, topic_data in grouped_articles_data.items():
                articles_in_topic = topic_data.get('articles', []) if isinstance(topic_data, dict) else topic_data
                all_articles_meta.extend(articles_in_topic)
            
            # 2. ✅ [핵심 수정] 기사 본문을 스크래핑하여 'content' 필드를 채웁니다.
            full_articles_with_content = []
            seen_urls = set()
            for article in all_articles_meta:
                url = article.get('url')
                if not url or url in seen_urls: continue
                seen_urls.add(url)
                try:
                    outlet = article.get('outlet')
                    scraper = SCRAPER_MAP.get(outlet.lower())
                    if not scraper: continue
                    # scrape_article_content는 title, outlet, date를 kwargs로 받을 수 있습니다.
                    article_data = scraper.scrape_article_content(
                        url, title=article.get('title'), outlet=outlet, date=article.get('date')
                    )
                    full_articles_with_content.append({
                        'outlet': outlet,
                        'title': article_data.title,
                        'url': article_data.url,
                        'content': article_data.main_text, # 'content'가 포함된 딕셔너리 생성
                        'date': article.get('date')
                    })
                except Exception as e:
                    logger.error(f"본문 수집 실패: {article['url']}, {e}")

            # 3. 분석을 위해 언론사별로 다시 묶어줍니다.
            articles_by_outlet = {}
            for article in full_articles_with_content:
                outlet = article.get('outlet', 'unknown')
                if outlet not in articles_by_outlet:
                    articles_by_outlet[outlet] = []
                articles_by_outlet[outlet].append(article)

            # 4. 분석 및 DB 저장
            analysis_result = analysis_engine.analyze_multiple_articles(
                articles_by_outlet,
                user_query,
                full_articles=full_articles_with_content, # 본문이 포함된 리스트를 전달
                enable_ocr=enable_ocr,
                enable_whisper=enable_whisper
            )
            # ✅ [핵심 수정] DB 저장 로직 추가
            if analysis_result and "error" not in analysis_result:
                db_handler.save_articles_metadata(user_query, full_articles_with_content)

            return jsonify({
                "success": True,
                "query": user_query,
                "extracted_keywords": [user_query],
                "analysis": analysis_result,
                "full_articles": full_articles_with_content
            })
        
        # ⭐⭐⭐ Case 2: 특정 주제만 분석
        if selected_topic and grouped_articles_data:
            logger.info(f"특정 주제 분석: {selected_topic}")
            
            topic_data = grouped_articles_data.get(selected_topic, {})
            target_articles_meta = topic_data.get('articles', []) if isinstance(topic_data, dict) else topic_data
            
            if not target_articles_meta:
                return jsonify({"error": f"'{selected_topic}' 주제의 기사를 찾을 수 없습니다."}), 404
            
            # ✅ [핵심 수정] 기사 본문을 스크래핑하여 'content' 필드를 채웁니다.
            full_articles_with_content = []
            for article in target_articles_meta:
                try:
                    outlet = article.get('outlet')
                    scraper = SCRAPER_MAP.get(outlet.lower())
                    if not scraper: continue
                    article_data = scraper.scrape_article_content(
                        article['url'], title=article.get('title'), outlet=outlet, date=article.get('date')
                    )
                    full_articles_with_content.append({
                        'outlet': outlet, 'title': article_data.title, 'url': article_data.url,
                        'content': article_data.main_text, 'date': article.get('date')
                    })
                except Exception as e:
                    logger.error(f"기사 원문 수집 실패: {article['url']}, {e}")
            
            # 분석을 위해 언론사별로 다시 묶어줍니다.
            articles_by_outlet_temp = {}
            for article in full_articles_with_content:
                outlet = article.get('outlet', 'unknown')
                if outlet not in articles_by_outlet_temp:
                    articles_by_outlet_temp[outlet] = []
                articles_by_outlet_temp[outlet].append(article)

            analysis_result = analysis_engine.analyze_multiple_articles(
                articles_by_outlet_temp,
                user_query,
                full_articles=full_articles_with_content,
                enable_ocr=enable_ocr,
                enable_whisper=enable_whisper
            )

            # ✅ [수정] 올바른 변수를 사용하여 DB 저장
            analysis_keyword_for_db = f"{user_query} - {selected_topic}"
            if analysis_result and "error" not in analysis_result:
                db_handler.save_articles_metadata(analysis_keyword_for_db, full_articles_with_content)
            
            return jsonify({
                "success": True,
                "query": f"{user_query} - {selected_topic}",
                "extracted_keywords": [selected_topic],
                "analysis": analysis_result,
                "full_articles": full_articles_with_content
            })
        
        # ⭐⭐⭐ Case 3: 처음 검색 (완전 간소화)
        logger.info(f"자연어 검색 시작: '{user_query}'")
        
        # 키워드 추출
        result = analysis_engine.extract_keywords_from_query(user_query)
        
        if len(result) == 4 and isinstance(result[3], list):  
            keywords, needs_grouping, is_too_vague, suggestions = result
            return jsonify({
                "is_too_vague": True,
                "message": f"'{user_query}'는 너무 광범위합니다.",
                "suggestions": suggestions,
                "original_query": user_query
            })
        else:
            keywords, _, days_ago = result
        
        # ⭐ keywords가 리스트인지 확인
        if not isinstance(keywords, list):
            keywords = [keywords]
        
        main_keyword = keywords[0] if keywords else user_query
        
        # ⭐⭐⭐ 네이버 API로 통합 검색 (날짜 계산 완전 제거)
        from scrapers.naver_api_scraper import naver_scraper
        
        logger.info(f"네이버 API 검색: '{main_keyword}'")
        
        # ⭐ sort 파라미터 제거
        all_articles = naver_scraper.search_articles(
            query=main_keyword,
            max_articles=200  # 충분한 양 확보
        )
        
        if not all_articles:
            return jsonify({
                "error": f"'{user_query}'에 대한 검색 결과가 없습니다."
            }), 404
        
        # ⭐ 언론사별로 자동 분류
        articles_by_outlet = {}
        for article in all_articles:
            outlet = article.get('outlet', 'unknown')
            if outlet not in articles_by_outlet:
                articles_by_outlet[outlet] = []
            articles_by_outlet[outlet].append(article)
        
        logger.info(f"검색 결과: {len(all_articles)}개 기사, {len(articles_by_outlet)}개 언론사")
        
        # 그룹핑 필요 여부 판단
        needs_grouping = len(all_articles) > 20
        
        if needs_grouping:
            grouped = analysis_engine.group_articles_by_topic(
                articles_by_outlet,
                user_query
            )
            
            # 주제별 중요도 계산
            topic_summary = {}
            total_articles_count = len(all_articles)
            
            for topic, topic_data in grouped.items():
                if isinstance(topic_data, dict):
                    articles = topic_data.get('articles', [])
                    summary_text = topic_data.get('summary', '')
                else:
                    articles = topic_data
                    summary_text = ''
                
                importance_score = analysis_engine.calculate_topic_importance(
                    topic, 
                    articles, 
                    user_query,
                    total_articles_count
                )
                
                topic_summary[topic] = {
                    'count': len(articles),
                    'importance': importance_score,
                    'summary': summary_text
                }
            
            return jsonify({
                "needs_topic_selection": True,
                "message": f"'{user_query}'에 대해 다음 주제들을 찾았습니다:",
                "topics": topic_summary,
                "grouped_articles": grouped,
                "total_articles": len(all_articles),
                "original_query": user_query,
                "extracted_keywords": keywords 
            })
        
        # 기사 원문 수집
        full_articles_content = []
        for outlet, articles in articles_by_outlet.items():
            for article in articles[:5]:  # 언론사당 최대 5개
                try:
                    scraper = SCRAPER_MAP.get(outlet.lower())
                    if not scraper:
                        continue
                        
                    article_data = scraper.scrape_article_content(
                        article['url'],
                        thumbnail_url=article.get('thumbnail_url'),
                        enable_whisper=False
                    )
                    full_articles_content.append({
                        'outlet': outlet,
                        'title': article_data.title,
                        'url': article_data.url,
                        'content': article_data.main_text,
                        'date': article.get('date', '날짜 정보 없음')
                    })
                except Exception as e:
                    logger.error(f"기사 수집 실패: {article['url']}, {e}")

        # 종합 분석
        analysis_result = analysis_engine.analyze_multiple_articles(
            articles_by_outlet,
            user_query,
            full_articles=full_articles_content,
            enable_ocr=enable_ocr,
            enable_whisper=enable_whisper
        )

        # ✅ [핵심 수정] DB 저장 버그 수정
        if analysis_result and "error" not in analysis_result:
            # 'full_articles_for_analysis'가 아닌 'full_articles_content'를 사용해야 합니다.
            if full_articles_content:
                  db_handler.save_articles_metadata(main_keyword, full_articles_content)


        return jsonify({
            "success": True,
            "query": user_query,
            "extracted_keywords": keywords,
            "analysis": analysis_result,
            "full_articles": full_articles_content
        })
        
    except Exception as e:
        logger.error(f"자연어 검색 실패: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({"error": str(e)}), 500

@app.route('/analyze-single-article', methods=['POST'])
def analyze_single_article():
    """사이드바 뉴스 클릭 시 단일 기사만 분석"""
    
    data = request.json
    url = data.get('url')
    media = data.get('media')
    title = data.get('title') # 클라이언트에서 넘어온 원래 제목
    thumbnail_url = data.get('thumbnail_url')
    
    if not url or not media:
        return jsonify({"error": "URL과 언론사 정보가 필요합니다."}), 400
    
    try:
        # 클라이언트에서 받은 제목으로 먼저 로그를 기록
        logger.info(f"단일 기사 분석: {title[:30]}...")
        
        # 스크래퍼로 기사 내용 가져오기 (외부 의존성 가정)
        from analyzer_engine import SCRAPER_MAP
        
        scraper = SCRAPER_MAP.get(media.lower())
        
        if not scraper:
            return jsonify({"error": f"지원하지 않는 언론사: {media}"}), 400
        
        article_data = scraper.scrape_article_content(
            url, 
            thumbnail_url=thumbnail_url,
            enable_whisper=False 
        )
        
        # ⭐ 핵심 수정된 부분: 스크래퍼 제목이 실패했을 경우 클라이언트 제목을 사용 (Fallback 로직) ⭐
        final_title = article_data.title
        # 스크래퍼가 제목을 못 가져왔거나 ("제목없음" 문자열로 반환했을 경우)
        if not final_title or final_title == "제목없음":
            final_title = title
        
        # Gemini로 간단한 요약 생성 (외부 의존성 가정)
        if analysis_engine.gemini_model:
            # 요약 프롬프트에 final_title 사용
            summary_prompt = f"""다음 뉴스 기사를 3-4문장으로 요약해주세요:

    제목: {final_title}
    본문: {article_data.main_text[:1500]}

    요약:"""
            
            response = analysis_engine.gemini_model.generate_content(summary_prompt)
            summary = response.text.strip()
        else:
            # Gemini 모델이 없을 경우 본문의 일부를 사용
            summary = article_data.main_text[:300] + "..."
        
        return jsonify({
            "success": True,
            "title": final_title, # 최종 제목 반환
            "summary": summary,
            "full_text": article_data.main_text,
            "url": url,
            "images": article_data.image_paths
        })
        
    except Exception as e:
        logger.error(f"단일 기사 분석 실패: {e}")
        return jsonify({"error": str(e)}), 500


@app.route('/ask-followup', methods=['POST'])
def ask_followup():
    data = request.json
    question = data.get('question', '').strip()
    context = data.get('context', {})
    
    if not question:
        return jsonify({"error": "질문을 입력해주세요."}), 400
    
    if not analysis_engine.gemini_model:
        return jsonify({"error": "AI 모델이 초기화되지 않았습니다."}), 500
    
    # ⭐⭐⭐ 세션 기반 대화 이력 저장 ⭐⭐⭐
    session_id = get_or_create_session()
    
    if session_id not in conversation_history:
        conversation_history[session_id] = []
    
    # 이전 대화 포함하여 프롬프트 생성
    previous_context = "\n".join([
        f"[{msg['role']}]: {msg['content'][:200]}" 
        for msg in conversation_history[session_id][-3:]  # 최근 3개만
    ])
    
    # ⭐⭐⭐ 기사 원문 추가 ⭐⭐⭐
    full_articles = context.get('full_articles', [])
    articles_text = ""
    
    if full_articles and len(full_articles) > 0:
        articles_text = "\n\n".join([
            f"[{art.get('outlet', 'unknown').upper()}] {art.get('title', '제목없음')}\n{art.get('content', '')[:800]}..."
            for art in full_articles[:3]  # 최대 3개만
        ])
    else:
        articles_text = "기사 원문 없음 (요약 정보만 사용)"
    
    # ⭐⭐⭐ 완전히 새로 작성된 프롬프트 ⭐⭐⭐
    prompt = f"""당신은 뉴스 분석 전문가입니다.

**이전 대화 내역**:
{previous_context if previous_context else "없음 (첫 질문)"}

**현재 분석된 뉴스 내용**:
- 핵심 요약: {context.get('summary', '요약 없음')}
- 주요 포인트:
{chr(10).join(f"  • {p}" for p in context.get('key_points', ['정보 없음']))}

**기사 원문 발췌** (참고용):
{articles_text}

**사용자의 새 질문**: "{question}"

---

**답변 형식** (반드시 아래 구조를 따르세요):

### 📌 핵심 답변
[2-3문장으로 핵심 답변. 기사에 없어도 일반 지식으로 답변 가능]

### 📊 관련 통계/배경 (있는 경우만)
- 통계1: [구체적 수치]
- 통계2: [구체적 수치]
[또는] 해당 정보 없음

### 📅 시기 정보
[관련 날짜나 기간 정보. 없으면 "시기 정보 확인 불가"]

### 🔍 분석 기사에서 확인된 내용
- [기사에서 직접 언급된 사실들]
- [없으면: "분석된 기사에서는 이 부분을 다루지 않았습니다"]

### 💡 추가로 알아두면 좋은 점
[전문가적 관점의 보충 설명 또는 주의사항]

### 🔗 더 알아보기
[추가 조사가 필요하면: "이 주제에 대해 더 자세히 조사하시겠습니까?" / 충분하면: 생략]

---

**중요**: 
1. 기사에 없는 내용도 **일반적으로 알려진 사실**이라면 답변하되, 출처를 명확히 구분하세요.
2. 기사 원문을 최우선으로 참고하되, 부족하면 요약 정보를 활용하세요.
3. 확실하지 않은 정보는 추측하지 말고 "확인 불가"라고 명시하세요."""

    try:
        response = analysis_engine.gemini_model.generate_content(prompt)
        answer = response.text.strip()
        
        # ⭐ 대화 이력에 추가
        conversation_history[session_id].append({"role": "user", "content": question})
        conversation_history[session_id].append({"role": "assistant", "content": answer})
        
        # 너무 길어지면 오래된 것 삭제
        if len(conversation_history[session_id]) > 20:
            conversation_history[session_id] = conversation_history[session_id][-20:]
        
        logger.info(f"꼬리 질문 처리 완료: {question[:30]}... (대화 {len(conversation_history[session_id])}개)")
        
        return jsonify({
            "success": True,
            "question": question,
            "answer": answer,
            "conversation_count": len(conversation_history[session_id]),
            "has_original_articles": len(full_articles) > 0  # ⭐ 디버그용
        })
        
    except Exception as e:
        logger.error(f"꼬리 질문 처리 실패: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({
            "error": f"답변 생성 실패: {str(e)}"
        }), 500

@app.route('/get-advanced-stats', methods=['POST'])
def get_advanced_stats():
    """⭐ 새 API: 고급 통계 제공"""
    data = request.json
    full_articles = data.get('full_articles', [])
    
    if not full_articles:
        return jsonify({"error": "기사 데이터가 없습니다"}), 400
    
    try:
        # 언론사 편향 분석
        outlet_bias = analysis_engine.statistics_analyzer.calculate_outlet_bias(full_articles)
        
        # 쟁점 타임라인
        controversy_timeline = analysis_engine.statistics_analyzer.calculate_controversy_timeline(full_articles)
        
        # 레이더 차트 생성
        bias_chart = analysis_engine.chart_generator.generate_controversy_comparison_chart(outlet_bias)
        
        return jsonify({
            "success": True,
            "outlet_bias": outlet_bias,
            "controversy_timeline": controversy_timeline,
            "charts": {
                "bias_radar": bias_chart
            }
        })
        
    except Exception as e:
        logger.error(f"고급 통계 생성 실패: {e}")
        return jsonify({"error": str(e)}), 500

@app.route('/reset-conversation', methods=['POST'])
def reset_conversation():
    session_id = get_or_create_session()
    if session_id in conversation_history:
        conversation_history[session_id] = []
    return jsonify({"success": True})


@app.route('/get-news-trends', methods=['POST'])
def get_news_trends():
    """네이버 데이터랩 뉴스 트렌드"""
    data = request.json
    keywords = data.get('keywords', [])
    start_date = data.get('start_date')
    end_date = data.get('end_date')
    
    # ⭐ 입력값 검증
    if not keywords:
        return jsonify({
            "success": False,
            "error": "키워드를 입력해주세요"
        }), 400
    
    if not start_date or not end_date:
        # ⭐ 날짜 미입력 시 기본값: 최근 30일
        from datetime import datetime, timedelta
        end_date = datetime.now().strftime("%Y-%m-%d")
        start_date = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d")
        logger.info(f"날짜 미입력 → 기본값 사용: {start_date} ~ {end_date}")
    
    # ⭐ 키워드가 문자열인 경우 리스트로 변환
    if isinstance(keywords, str):
        keywords = [kw.strip() for kw in keywords.split(',')]
    
    try:
        logger.info(f"트렌드 요청: {keywords}, {start_date} ~ {end_date}")
        result = analysis_engine.get_news_trends(keywords, start_date, end_date)
        return jsonify(result)
    
    except Exception as e:
        logger.error(f"트렌드 조회 중 예외: {e}")
        import traceback
        traceback.print_exc()
        return jsonify({
            "success": False,
            "error": f"트렌드 조회 실패: {str(e)}"
        }), 500
@app.route('/get-latest-headlines', methods=['GET'])
def get_latest_headlines():
    """전체 언론사 최신 뉴스 5개"""
    try:
        from scrapers.naver_api_scraper import naver_scraper
        articles = naver_scraper.search_articles(query="뉴스", max_articles=10)
        return jsonify({"articles": articles[:5]})
    except Exception as e:
        return jsonify({"error": str(e)}), 500
    
@app.route('/get-keyword-headlines', methods=['POST'])
def get_keyword_headlines():
    """⭐ 특정 키워드 관련 헤드라인 반환"""
    keyword = request.json.get('keyword', '뉴스')
    
    try:
        from scrapers.naver_api_scraper import naver_scraper
        # 검색어가 있으면 해당 검색어로 뉴스 5개를 가져옵니다.
        articles = naver_scraper.search_articles(query=keyword, max_articles=5)
        return jsonify({"success": True, "articles": articles})
    except Exception as e:
        logger.error(f"키워드 헤드라인 조회 실패: {e}")
        return jsonify({"error": str(e)}), 500
  
@app.route('/get-logged-articles', methods=['POST'])
def get_logged_articles_api():
    data = request.json
    keyword = data.get('keyword')
    sub_keyword = data.get('subKeyword') # ⭐ 프론트와 이름 맞춤
    start_date = data.get('startDate')
    end_date = data.get('endDate')
    
    try:
        articles = db_handler.get_saved_articles(
            keyword=keyword,
            sub_keyword=sub_keyword, # ⭐ 전달
            start_date=start_date,
            end_date=end_date
        )
        # ObjectId는 JSON으로 직렬화할 수 없으므로 문자열로 변환
        for article in articles:
            article['_id'] = str(article['_id'])
            
        return jsonify({"success": True, "articles": articles})
    except Exception as e:
        logger.error(f"DB 로그 조회 API 오류: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

@app.route('/get-db-keyword-trend', methods=['POST'])
def get_db_keyword_trend():
    data = request.json
    keyword = data.get('keyword')
    start_date = data.get('startDate')
    end_date = data.get('endDate')
    
    if not all([keyword, start_date, end_date]):
        return jsonify({"success": False, "error": "모든 필드를 입력해야 합니다."}), 400
        
    try:
        trend_data = db_handler.get_daily_trend_for_keyword(keyword, start_date, end_date)
        return jsonify({"success": True, "trend": trend_data})
    except Exception as e:
        logger.error(f"DB 트렌드 API 오류: {e}")
        return jsonify({"success": False, "error": str(e)}), 500

    
if __name__ == '__main__':
    if not os.path.exists('downloads'): os.makedirs('downloads')
    app.run(debug=True, host='0.0.0.0', port=5001)