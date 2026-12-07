"""Plotly renderers consume analysis results; they never calculate financial metrics."""
import plotly.graph_objects as go

COLORS = dict(AAPL='#214DD1', MSFT='#B34718', GOOGL='#0B7657', AMZN='#993989',
              NVDA='#805A13', META='#006F92', TSLA='#3E4857')


def figure(results, field, title, start, end, focus, height=340, overview=False):
    dates = sorted({p['date'] for r in results for p in r['series']})
    fig = go.Figure()
    for result in results:
        by_date = {p['date']: p for p in result['series']}
        original = 'volume' if field in ('volume', 'relative_volume') else 'adj_close'
        custom = [[result['symbol'], d, by_date.get(d, {}).get(original)] for d in dates]
        suffix = '×' if field == 'relative_volume' else ''
        number_format = ',.0f' if field == 'volume' else '.2f'
        original_format = ',.0f' if original == 'volume' else '.2f'
        fig.add_trace(go.Scatter(
            x=dates, y=[by_date.get(d, {}).get(field) for d in dates],
            name=result['symbol'], mode='lines+markers', connectgaps=False, customdata=custom,
            marker=dict(size=4, color=COLORS[result['symbol']]),
            line=dict(color=COLORS[result['symbol']], width=3 if result['symbol'] == focus else 1.8, dash='solid'),
            hovertemplate=f"%{{customdata[0]}} · %{{x}}<br>{title}: %{{y:{number_format}}}{suffix}<br>Original {original}: %{{customdata[2]:{original_format}}}<extra></extra>",
        ))
    fig.update_layout(
        height=height, margin=dict(l=12, r=12, t=48 if not overview else 8, b=12),
        paper_bgcolor='#FFFFFF', plot_bgcolor='#FFFFFF', font=dict(family='system-ui, sans-serif', color='#465A70', size=12),
        hoverlabel=dict(bgcolor='#11243D', font_color='#F8FBFF', bordercolor='#11243D'),
        dragmode='select', selectdirection='h', hovermode='closest',
        legend=dict(orientation='h', y=1.02, yanchor='bottom', itemclick=False, itemdoubleclick=False),
        showlegend=not overview,
        xaxis=dict(type='date', range=[start, end], fixedrange=True, gridcolor='#E5ECF4', automargin=True),
        yaxis=dict(title=None if overview else title, fixedrange=True, gridcolor='#E5ECF4', automargin=True, tickformat='~s' if field == 'volume' else None),
    )
    if field == 'relative_volume':
        fig.add_hline(y=1, line_dash='dash', line_color='#536171', annotation_text='1× preceding-20 baseline')
    return fig
