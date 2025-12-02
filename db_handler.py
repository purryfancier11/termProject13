# db_handler.py
import pymongo
from datetime import datetime
import logging
import configparser
import certifi

logger = logging.getLogger(__name__)

# 클래스 이름을 원래대로 되돌리는 것이 명확합니다.
class NewsDatabase:
    def __init__(self, connection_string):
        self.client = None
        if not connection_string:
            logger.warning("MongoDB 연결 문자열이 없어 DB 기능을 비활성화합니다.")
            return
        try:
            self.client = pymongo.MongoClient(
                connection_string,
                tls=True,
                tlsAllowInvalidCertificates=True
            )
            self.client.admin.command('ping')
            logger.info("✅ MongoDB 연결 및 Ping 테스트 성공!")

            self.db = self.client["news_analyzer_db"]
            # ▼▼▼▼▼ 여기가 핵심! "analysis_log" -> "articles" 로 변경 ▼▼▼▼▼
            self.collection = self.db["articles"]
            # ▲▲▲▲▲ 여기까지 변경 ▲▲▲▲▲

            # 인덱스는 기존 컬렉션에 이미 생성되어 있을 수 있지만,
            # 코드상에 남겨두어 일관성을 유지합니다. (없으면 생성, 있으면 무시)
            self.collection.create_index("keyword")
            self.collection.create_index("date") # 스크린샷에 'date' 필드가 있으므로 이것을 사용
            self.collection.create_index("crawled_at") # 스크린샷 필드명과 일치
            
        except Exception as e:
            logger.error(f"❌ MongoDB 연결 실패: {e}")
            self.client = None

    # 함수 이름도 원래의 의도에 맞게 되돌립니다.
    def save_articles_metadata(self, keyword: str, articles: list):
        if not self.client or not articles:
            return

        operations = []
        for article in articles:
            op = pymongo.UpdateOne(
                {'url': article['url']},
                {'$setOnInsert': {
                    'keywords': [keyword], # 스크린샷과 동일하게 배열로 저장
                    'title': article.get('title', '제목 없음'),
                    'url': article['url'],
                    'outlet': article.get('outlet', '언론사 없음'),
                    'date': article.get('date', '날짜 없음'), # 'article_date' -> 'date'
                    'crawled_at': datetime.now() # 'created_at' -> 'crawled_at'
                }},
                upsert=True
            )
            operations.append(op)
        
        if operations:
            try:
                self.collection.bulk_write(operations, ordered=False)
                logger.info(f"'{keyword}' 분석에 사용된 기사 {len(operations)}개를 DB에 기록했습니다.")
            except pymongo.errors.BulkWriteError:
                pass
            except Exception as e:
                logger.error(f"DB 기록 오류: {e}")

    def get_saved_articles(self, keyword: str = None, sub_keyword: str = None, start_date: str = None, end_date: str = None):
        if not self.client: return []

        query = {}
        if keyword and keyword.strip():
            query['keywords'] = {'$regex': keyword.strip(), '$options': 'i'}
        
        # ⭐ sub_keyword가 있으면 title 필드도 검색
        if sub_keyword and sub_keyword.strip():
            query['title'] = {'$regex': sub_keyword.strip(), '$options': 'i'}
        
        date_query = {}
        if start_date: date_query['$gte'] = start_date.replace('-', '.')
        if end_date: date_query['$lte'] = end_date.replace('-', '.')
        
        if date_query:
            query['date'] = date_query

        logger.info(f"최종 DB 쿼리: {query}")
        try:
            # 정렬 필드도 'crawled_at'으로 변경
            results = self.collection.find(query).sort("crawled_at", pymongo.DESCENDING).limit(500)
            result_list = [doc for doc in results]
            logger.info(f"DB 조회 결과: {len(result_list)}개 문서 찾음")
            return result_list
        except Exception as e:
            logger.error(f"DB 조회 오류: {e}")
            return []
        
    def get_daily_trend_for_keyword(self, keyword: str, start_date: str, end_date: str):
        if not self.client: return []

        pipeline = [
            {
                '$match': {
                    'keywords': {'$regex': keyword.strip(), '$options': 'i'},
                    'date': {'$gte': start_date.replace('-', '.'), '$lte': end_date.replace('-', '.')}
                }
            },
            {
                '$group': {
                    '_id': '$date',  # 날짜별로 그룹화
                    'count': {'$sum': 1}  # 각 그룹의 문서 수 계산
                }
            },
            {
                '$sort': {'_id': 1}  # 날짜순으로 정렬
            },
            {
                '$project': { # 필드 이름 변경
                    '_id': 0,
                    'date': '$_id',
                    'count': '$count'
                }
            }
        ]
        
        try:
            results = list(self.collection.aggregate(pipeline))
            logger.info(f"'{keyword}' 일별 트렌드 집계: {len(results)}일치 데이터")
            return results
        except Exception as e:
            logger.error(f"DB 트렌드 집계 오류: {e}")
            return []    



# config.ini에서 연결 문자열을 읽어와 인스턴스 생성
config = configparser.ConfigParser()
config.read('config.ini', encoding='utf-8')
mongo_uri = config.get('mongodb', 'uri', fallback=None)

db_handler = NewsDatabase(mongo_uri)