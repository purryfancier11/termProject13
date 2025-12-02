# 📁 analytics/chart_generator.py (Plotly 버전)

import plotly.graph_objects as go
import plotly.express as px
import base64
from io import BytesIO
import logging

logger = logging.getLogger(__name__)

class ChartGenerator:
    """Plotly 기반 차트 생성 (환경 충돌 없음)"""

    def __init__(self):
        logger.info("ChartGenerator 초기화 완료 (Plotly 사용)")

    def _fig_to_base64(self, fig) -> str:
        """Plotly Figure를 Base64 PNG로 변환"""
        img_bytes = fig.to_image(format="png", width=1000, height=600, scale=2)
        return base64.b64encode(img_bytes).decode('utf-8')

    def generate_outlet_comparison_chart(self, outlet_stats: dict) -> str:
        """⭐ 언론사별 기사 수 비교 차트 (수평 막대)"""
        if not outlet_stats:
            return ""
        
        outlets = list(outlet_stats.keys())
        counts = [stats['total_count'] for stats in outlet_stats.values()]
        percentages = [stats['percentage'] for stats in outlet_stats.values()]
        
        fig = go.Figure(data=[
            go.Bar(
                y=outlets,
                x=counts,
                orientation='h',
                text=[f"{c}개 ({p}%)" for c, p in zip(counts, percentages)],
                textposition='outside',
                marker=dict(color='#667eea')
            )
        ])
        
        fig.update_layout(
            title=dict(text='언론사별 기사 수', font=dict(size=20, family='Malgun Gothic')),
            xaxis_title='기사 수',
            font=dict(family='Malgun Gothic', size=12),
            plot_bgcolor='white',
            showlegend=False,
            height=400
        )
        
        return self._fig_to_base64(fig)

    def generate_keyword_chart(self, keyword_freq: dict) -> str:
        """키워드 빈도 수평 막대 차트"""
        if not keyword_freq:
            return ""

        keyword_items = list(keyword_freq.items())[:15]
        keywords = [item[0] for item in keyword_items]
        freqs = [item[1] for item in keyword_items]
        
        fig = go.Figure(data=[
            go.Bar(
                y=keywords[::-1],  # 상위부터 표시
                x=freqs[::-1],
                orientation='h',
                text=freqs[::-1],
                textposition='outside',
                marker=dict(color='#4e79a7')
            )
        ])
        
        fig.update_layout(
            title=dict(text='주요 키워드 Top 15', font=dict(size=20, family='Malgun Gothic')),
            xaxis_title='빈도 수',
            font=dict(family='Malgun Gothic', size=12),
            plot_bgcolor='white',
            showlegend=False,
            height=600
        )
        
        return self._fig_to_base64(fig)
    
    
    
    def generate_controversy_comparison_chart(self, outlet_positions: dict) -> str:
        """⭐ 새 차트: 언론사별 쟁점 보도 경향 (레이더 차트)"""
        if not outlet_positions or len(outlet_positions) < 2:
            return ""
        
        categories = list(next(iter(outlet_positions.values())).keys())
        
        fig = go.Figure()
        
        colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728']
        for i, (outlet, scores) in enumerate(outlet_positions.items()):
            fig.add_trace(go.Scatterpolar(
                r=list(scores.values()),
                theta=categories,
                fill='toself',
                name=outlet.upper(),
                line=dict(color=colors[i % len(colors)])
            ))
        
        fig.update_layout(
            polar=dict(
                radialaxis=dict(visible=True, range=[0, 100])
            ),
            title=dict(text='언론사별 쟁점 보도 경향', font=dict(size=20, family='Malgun Gothic')),
            font=dict(family='Malgun Gothic', size=12),
            showlegend=True
        )
        
        return self._fig_to_base64(fig)
    

    def generate_sentiment_pie(self, sentiment_data: dict) -> str:
        """감정 분석 파이 차트 (긍정/중립/부정)"""
        if not sentiment_data or 'distribution' not in sentiment_data:
            return ""
        
        dist = sentiment_data['distribution']
        labels = list(dist.keys())
        values = list(dist.values())
        
        colors = ['#4ade80', '#94a3b8', '#f87171']  # 초록, 회색, 빨강
        
        fig = go.Figure(data=[
            go.Pie(
                labels=labels,
                values=values,
                marker=dict(colors=colors),
                textinfo='label+percent',
                textfont=dict(size=14, family='Malgun Gothic')
            )
        ])
        
        fig.update_layout(
            title=dict(text='보도 감정 분석', font=dict(size=20, family='Malgun Gothic')),
            font=dict(family='Malgun Gothic', size=12),
            showlegend=True
        )
        
        return self._fig_to_base64(fig)

    def generate_outlet_frame_radar(self, outlet_frames: dict) -> str:
        """언론사별 보도 프레임 레이더 차트"""
        if not outlet_frames or len(outlet_frames) < 2:
            return ""
        
        # 첫 번째 언론사의 키를 카테고리로 사용
        categories = list(next(iter(outlet_frames.values())).keys())
        
        fig = go.Figure()
        
        colors = ['#667eea', '#f56565', '#48bb78', '#ed8936']
        for i, (outlet, scores) in enumerate(outlet_frames.items()):
            fig.add_trace(go.Scatterpolar(
                r=list(scores.values()),
                theta=categories,
                fill='toself',
                name=outlet.upper(),
                line=dict(color=colors[i % len(colors)])
            ))
        
        fig.update_layout(
            polar=dict(
                radialaxis=dict(visible=True, range=[0, 100])
            ),
            title=dict(text='언론사별 보도 프레임', font=dict(size=20, family='Malgun Gothic')),
            font=dict(family='Malgun Gothic', size=12),
            showlegend=True
        )
        
        return self._fig_to_base64(fig)

    def generate_controversy_network(self, controversy_structure: dict) -> str:
        """찬반 논쟁 구조 시각화 (수평 막대 차트)"""
        if not controversy_structure:
            return ""
        
        pro_count = len(controversy_structure.get('찬성/긍정 의견', []))
        con_count = len(controversy_structure.get('반대/비판 의견', []))
        
        fig = go.Figure()
        
        fig.add_trace(go.Bar(
            y=['논쟁 구조'],
            x=[pro_count],
            name='찬성/긍정',
            orientation='h',
            marker=dict(color='#4ade80'),
            text=f'{pro_count}개',
            textposition='inside'
        ))
        
        fig.add_trace(go.Bar(
            y=['논쟁 구조'],
            x=[con_count],
            name='반대/비판',
            orientation='h',
            marker=dict(color='#f87171'),
            text=f'{con_count}개',
            textposition='inside'
        ))
        
        fig.update_layout(
            title=dict(text='찬반 논쟁 구조', font=dict(size=20, family='Malgun Gothic')),
            barmode='stack',
            font=dict(family='Malgun Gothic', size=12),
            showlegend=True,
            height=300
        )
        
        return self._fig_to_base64(fig)