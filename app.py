"""Magnificent Seven Research Workbench. Run: streamlit run app.py."""
from datetime import date
import html
from pathlib import Path
import re
from types import MappingProxyType

import pandas as pd
import streamlit as st

from dashboard_analysis import SYMBOLS, analyze
from dashboard_charts import COLORS, figure
from dashboard_data import load
from dashboard_state import (METRICS, add_candidate, export_csv, initial_state,
                             query_events, reconcile_focus, set_companies,
                             set_range, sorted_metrics)

st.set_page_config(page_title='Magnificent Seven Research Workbench', page_icon='📊', layout='wide')
st.html(Path(__file__).with_name('workbench.css'))


@st.cache_resource(show_spinner='Validating historical snapshot…', max_entries=1)
def cached_load():
    tables, metadata = load()
    # Share the validated snapshot across reruns and sessions. Session controls
    # live in st.session_state, separately from this read-only source data.
    readonly_tables = MappingProxyType({
        name: tuple(MappingProxyType(row) for row in rows)
        for name, rows in tables.items()
    })
    return readonly_tables, metadata


try:
    tables, meta = cached_load()
except (ValueError, FileNotFoundError, OSError) as error:
    st.error(str(error))
    st.stop()

prices = tables['prices']
if 'research' not in st.session_state:
    st.session_state.research = initial_state(meta)
state = st.session_state.research
state.setdefault('period_preset', 'Custom')
state.setdefault('selected_point', None)


def sync_range_controls():
    st.session_state.start_input = date.fromisoformat(state['start'])
    st.session_state.end_input = date.fromisoformat(state['end'])
    st.session_state.navigator = (date.fromisoformat(state['start']), date.fromisoformat(state['end']))
    st.session_state.focus_date_input = date.fromisoformat(state['focus_date'])
    st.session_state.evidence_interval_input = (date.fromisoformat(state['start']), date.fromisoformat(state['end']))


def change_range(start, end, snap=False):
    try:
        set_range(state, str(start), str(end), meta, prices, snap=snap)
        state['period_preset'] = 'Custom'
        state['selected_point'] = None
        state['scope'] = 'Selected interval'
        st.session_state.event_scope = 'Selected interval'
        st.session_state.evidence_scope_choice = 'Select an interval'
        sync_range_controls()
        st.session_state.notice = None
    except ValueError as error:
        st.session_state.notice = str(error)


def apply_period(preset):
    cutoff = pd.Timestamp(meta['cutoff'])
    if preset == '3M':
        target = cutoff - pd.DateOffset(months=3)
        start = next((day for day in meta['dates'] if pd.Timestamp(day) >= target), meta['min_date'])
    elif preset == '1Y':
        target = cutoff - pd.DateOffset(years=1)
        start = next((day for day in meta['dates'] if pd.Timestamp(day) >= target), meta['min_date'])
    else:
        start = meta['min_date']
    change_range(start, meta['cutoff'], snap=True)
    if not st.session_state.get('notice'):
        state['period_preset'] = preset


def apply_custom_range():
    change_range(st.session_state.start_input, st.session_state.end_input)


def apply_evidence_interval():
    interval = st.session_state.get('evidence_interval_input')
    if isinstance(interval, (tuple, list)) and len(interval) == 2 and all(interval):
        change_range(interval[0], interval[1], snap=True)


def change_evidence_scope():
    choice = st.session_state.evidence_scope_choice
    state['scope'] = 'Selected interval' if choice == 'Select an interval' else 'Selected date'
    st.session_state.event_scope = state['scope']


def choose_suggested_date(widget_key, point_by_label):
    label = st.session_state.get(widget_key)
    point = point_by_label.get(label)
    if point:
        focus_date(point['date'], state['focus'], True)
        state['scope'] = 'Selected date'
        st.session_state.event_scope = 'Selected date'
        st.session_state.evidence_scope_choice = 'Selected date'


def toggle_company(symbol):
    selected = list(state['companies'])
    if symbol in selected:
        selected.remove(symbol)
    else:
        selected.append(symbol)
    try:
        set_companies(state, selected, prices)
        state['selected_point'] = None
        st.session_state.focus_company = state['focus']
        clear_comparison_selection()
        st.session_state.focus_date_input = date.fromisoformat(state['focus_date'])
        st.session_state.notice = None
    except ValueError as error:
        st.session_state.notice = str(error)


def show_all_companies():
    set_companies(state, SYMBOLS, prices)
    state['selected_point'] = None
    st.session_state.focus_company = state['focus']
    st.session_state.focus_date_input = date.fromisoformat(state['focus_date'])
    clear_comparison_selection()


def focus_company(symbol=None):
    state['focus'] = symbol or st.session_state.focus_company
    reconcile_focus(state, prices)
    selected_point = state.get('selected_point')
    if selected_point and selected_point[0] != state['focus']:
        state['selected_point'] = None
    st.session_state.focus_company = state['focus']
    st.session_state.focus_date_input = date.fromisoformat(state['focus_date'])
    clear_comparison_selection()


def clear_comparison_selection():
    table_key = st.session_state.get('_comparison_table_key')
    if table_key:
        st.session_state.pop(table_key, None)


def focus_comparison_row(table_key, symbols):
    table_state = st.session_state.get(table_key)
    rows = table_state.selection.rows if table_state else []
    if not rows:
        return
    symbol = symbols[rows[-1]]
    state['focus'] = symbol
    reconcile_focus(state, prices)
    if state.get('selected_point') and state['selected_point'][0] != symbol:
        state['selected_point'] = None
    st.session_state.focus_company = symbol
    st.session_state.focus_date_input = date.fromisoformat(state['focus_date'])


def chart_selected(key):
    selection = st.session_state[key]['selection']
    boxes = selection.get('box', [])
    if boxes:
        bounds = boxes[-1].get('x', [])
        if len(bounds) == 2:
            low, high = sorted(pd.Timestamp(value) for value in bounds)
            dates = [day for day in meta['dates'] if low <= pd.Timestamp(day) <= high]
            if dates:
                change_range(dates[0], dates[-1], snap=True)
            else:
                st.session_state.notice = 'No observed dates in that selection.'
    elif selection.get('points'):
        point = selection['points'][-1]
        custom = point.get('customdata') or []
        if len(custom) < 2:
            return
        symbol, day = custom[:2]
        if symbol not in state['companies']:
            return
        state.update(focus=symbol, focus_date=day, scope='Selected date',
                     selected_point=(symbol, day))
        clear_comparison_selection()
        st.session_state.focus_company = symbol
        st.session_state.focus_date_input = date.fromisoformat(day)
        st.session_state.event_scope = 'Selected date'
        st.session_state.evidence_scope_choice = 'Selected date'


def focus_date(day, symbol=None, mark_point=False):
    symbol = symbol or state['focus']
    state.update(focus=symbol, focus_date=day, scope='Selected date',
                 selected_point=(symbol, day) if mark_point else None)
    st.session_state.focus_company = symbol
    st.session_state.focus_date_input = date.fromisoformat(day)
    st.session_state.event_scope = 'Selected date'


def add_to_shortlist(symbol, metrics):
    try:
        add_candidate(state, next(result for result in metrics if result['symbol'] == symbol), meta['cutoff'])
        st.session_state.notice = f'{symbol} saved with a frozen research snapshot.'
    except ValueError as error:
        st.session_state.notice = str(error)


def source_text(text):
    style = 'font-family:system-ui,sans-serif;font-size:14px;line-height:1.65;white-space:pre-wrap;overflow-wrap:anywhere;user-select:text'
    st.html(f'<div class="source-text" style="{style}">{html.escape(text or "No excerpt supplied")}</div>')


def choose_event(key, records):
    selected = next(record for record in records if record['id'] == st.session_state[key])
    state['focus_date'] = selected['date']
    state['scope'] = 'Selected date'
    state['selected_point'] = None
    st.session_state.focus_date_input = date.fromisoformat(selected['date'])
    st.session_state.event_scope = 'Selected date'
    st.session_state.evidence_scope_choice = 'Selected date'


def digest_preview(text):
    clean = ' '.join((text or '').split()).lstrip('-*• ')
    sentence = re.split(r'(?<=[.!?])\s+(?=[A-Z0-9])', clean, maxsplit=1)[0]
    return sentence.rstrip('…').rstrip()


def filing_preview(text):
    paragraphs = [part.strip() for part in (text or '').split('\n\n') if part.strip()]
    if paragraphs and re.match(r'^Item\s+[\dA-Z]', paragraphs[0], flags=re.IGNORECASE):
        paragraphs = paragraphs[1:]
    return digest_preview(paragraphs[0]) if paragraphs else ''


def price_summary(result, day):
    point = next((entry for entry in result['series'] if entry['date'] == day), None)
    if not point:
        return None
    return point


def render_filing_evidence():
    interval_filings = query_events(tables['filings'], state['focus'], state['start'], state['end'])
    filing_dates = list(dict.fromkeys(record['date'] for record in interval_filings))
    if filing_dates:
        picker_key = f"filing_jump_{state['focus']}_{state['start']}_{state['end']}"

        def jump_to_filing():
            day = st.session_state[picker_key]
            if day:
                focus_date(day)
                st.session_state.evidence_scope_choice = 'Selected date'
                st.session_state[picker_key] = None

        st.selectbox('Jump to a filing date', [None, *filing_dates], key=picker_key,
                     format_func=lambda day: day or 'Choose an available filing date',
                     on_change=jump_to_filing)
    if state.get('scope') == 'Selected interval':
        start, end = state['start'], state['end']
        scope_label = 'selected interval'
    else:
        start = end = state['focus_date']
        scope_label = f"{state['focus_date']}"
    matches = query_events(tables['filings'], state['focus'], start, end)
    with st.expander(f"Filings · {len(matches):,} for {scope_label}",
                     expanded=bool(matches) and state['scope'] == 'Selected date'):
        if not matches:
            st.caption(f'No filings for {state["focus"]} in {scope_label}.')
            return
        company_names = {
            'AAPL': 'Apple', 'AMZN': 'Amazon', 'GOOGL': 'Alphabet', 'META': 'Meta',
            'MSFT': 'Microsoft', 'NVDA': 'NVIDIA', 'TSLA': 'Tesla',
        }
        company = company_names.get(state['focus'], state['focus'])
        for record in matches:
            with st.expander(f"{company} · {record['date']} · {record['document_type']}", expanded=False):
                mda_summary = filing_preview(record.get('mda_content'))
                risk_summary = filing_preview(record.get('risk_content'))
                summary_parts = []
                if mda_summary:
                    summary_parts.append(f"MD&A: {mda_summary}")
                if risk_summary:
                    summary_parts.append(f"Risk factors: {risk_summary}")
                if summary_parts:
                    st.markdown(
                        '<div class="summary-pill"><strong>Filing summary</strong>'
                        f"{html.escape(' '.join(summary_parts))}</div>",
                        unsafe_allow_html=True,
                    )
                with st.expander('Full filing excerpts', expanded=False):
                    mda_tab, risk_tab = st.tabs(['MD&A excerpt', 'Risk excerpt'])
                    with mda_tab:
                        source_text(record['mda_content'])
                    with risk_tab:
                        source_text(record['risk_content'])


def build_suggested_dates(result, news_rows):
    news_dates = {record['date'] for record in news_rows
                  if record['symbol'] == state['focus'] and state['start'] <= record['date'] <= state['end']}
    eligible = [point for point in result['series']
                if point['date'] in news_dates and point['daily_return'] is not None]
    return sorted(eligible, key=lambda point: abs(point['daily_return']), reverse=True)[:3]


def render_selected_news(news_rows, selected_day):
    records = [record for record in news_rows
               if record['symbol'] == state['focus'] and record['date'] == selected_day]
    if not records:
        st.caption('No news digest is dated to this observation.')
        return
    render_news_digests(records)


def render_news_digests(records, moves=None):
    """Show one overview, then keep each full digest tucked into its own pill."""
    unique_summaries = []
    seen = set()
    for record in records:
        summary = digest_preview(record.get('highlights'))
        normalized = summary.casefold()
        if summary and normalized not in seen:
            seen.add(normalized)
            unique_summaries.append(summary)
    overview = ' '.join(unique_summaries)
    if overview:
        st.markdown(
            f'<div class="summary-pill"><strong>Overall summary</strong>{html.escape(overview)}</div>',
            unsafe_allow_html=True,
        )
    if not records:
        return

    company_names = {
        'AAPL': 'Apple', 'AMZN': 'Amazon', 'GOOGL': 'Alphabet', 'META': 'Meta',
        'MSFT': 'Microsoft', 'NVDA': 'NVIDIA', 'TSLA': 'Tesla',
    }
    company = company_names.get(records[0].get('symbol'), records[0].get('symbol', 'Company'))
    with st.expander(f"Read matching news digests · {len(records)}", expanded=False):
        for record in records:
            move = (moves or {}).get(record['date'])
            move_label = f" · {move:+.1%}" if move is not None else ''
            with st.expander(f"{company} · {record['date']}{move_label} · News digest", expanded=False):
                preview = digest_preview(record.get('highlights'))
                if preview:
                    st.markdown(
                        f'<div class="summary-pill"><strong>Digest summary</strong>{html.escape(preview)}</div>',
                        unsafe_allow_html=True,
                    )
                with st.expander('Full news digest', expanded=False):
                    source_text(record.get('highlights'))
                    article_url = next((record.get(key) for key in ('url', 'article_url', 'link')
                                        if record.get(key)), None)
                    if article_url:
                        st.link_button('Open original article', article_url)
                    else:
                        st.caption('Original article link is not included in this dataset.')
                    st.caption('Digest source: TheFinAI/Herculean.')


def render_interval_news(news_rows, suggested_points):
    if not suggested_points:
        st.caption('No matching news digests on observed price dates in this interval.')
        return
    records = []
    moves = {}
    for point in suggested_points:
        matching = [record for record in news_rows
                    if record['symbol'] == state['focus'] and record['date'] == point['date']]
        records.extend(matching)
        moves[point['date']] = point['daily_return']
    if records:
        render_news_digests(records, moves)
    else:
        st.caption('No matching news digests on observed price dates in this interval.')


if 'start_input' not in st.session_state:
    sync_range_controls()
for symbol in SYMBOLS:
    st.session_state.setdefault(f'company_{symbol}', symbol in state['companies'])
st.session_state.setdefault('focus_company', state['focus'])
st.session_state.setdefault('price_mode', 'Indexed to 100')
st.session_state.setdefault('volume_mode', 'Shares')
st.session_state.setdefault('event_scope', state.get('scope', 'Selected interval'))
st.session_state.setdefault(
    'evidence_scope_choice',
    'Select an interval' if state.get('scope') == 'Selected interval' else 'Selected date',
)
st.session_state.setdefault('evidence_interval_input',
                             (date.fromisoformat(state['start']), date.fromisoformat(state['end'])))

def display_date(day):
    value = date.fromisoformat(day)
    return f"{value:%b} {value.day}, {value.year}"


st.html(f"""
<section class="research-masthead" aria-labelledby="workbench-title">
  <div>
    <p class="masthead-label">Equity research</p>
    <h1 id="workbench-title">Magnificent Seven<br class="masthead-break"> Research Workbench</h1>
    <p class="masthead-description">Compare prices and trading activity. Select a chart point or company to explore related news and filings.</p>
  </div>
  <dl class="masthead-context">
    <div><dt>Selected date range</dt><dd>{display_date(state['start'])} – {display_date(state['end'])}</dd></div>
    <div><dt>Full price data coverage</dt><dd>{display_date(meta['min_date'])} – {display_date(meta['cutoff'])}</dd></div>
  </dl>
</section>
""")


# 1. Compact header and shared range/company controls.
with st.container(border=True, key='filter_panel'):
    period_columns = st.columns(3)
    for column, preset in zip(period_columns, ['3M', '1Y', 'Full history']):
        column.button(preset, key=f'period_{preset.lower().replace(" ", "_")}',
                      on_click=apply_period, args=(preset,), width='stretch',
                      type='primary' if state['period_preset'] == preset else 'secondary')

    company_rules = []
    for symbol in SYMBOLS:
        selected = symbol in state['companies']
        shade = '#EDF3F7' if selected else '#FFFFFF'
        color = COLORS[symbol]
        company_rules.append(f'.st-key-company_toggle_{symbol} button{{background:{shade};color:{color};border:2px solid {color};font-weight:650}}')
        company_rules.append(f'.st-key-company_toggle_{symbol} button:hover{{background:{color};color:#fff}}')
    st.markdown('<style>' + ''.join(company_rules) + '</style>', unsafe_allow_html=True)
    company_columns = st.container(key='company_filters').columns(8)
    for column, symbol in zip(company_columns, SYMBOLS):
        selected = symbol in state['companies']
        column.button(f"{'✓' if selected else '+'} {symbol}", key=f'company_toggle_{symbol}',
                      on_click=toggle_company, args=(symbol,), width='stretch')
    company_columns[-1].button('Show all', key='show_all_companies', on_click=show_all_companies,
                               help='Restore all seven company lines', width='stretch')

    date_col, custom_col = st.columns([3, 2])
    date_col.caption('Price data: TheFinAI/Herculean')
    with custom_col.expander('Custom dates', expanded=False):
        with st.form('date_range'):
            st.date_input('Start date', key='start_input', min_value=date.fromisoformat(meta['min_date']), max_value=date.fromisoformat(meta['cutoff']))
            st.date_input('End date', key='end_input', min_value=date.fromisoformat(meta['min_date']), max_value=date.fromisoformat(meta['cutoff']))
            st.form_submit_button('Apply dates', on_click=apply_custom_range, width='stretch')
    if st.session_state.get('notice'):
        st.info(st.session_state.notice)

results = analyze(prices, state['companies'], state['start'], state['end'])

# 2. Price performance.
with st.container(border=True, key='chart_panel'):
    st.subheader('Price performance')
    focused_result = next(result for result in results if result['symbol'] == state['focus'])
    focused_return = focused_result['period_return']
    st.radio('Price display', ['Indexed to 100', 'Source units'], horizontal=True,
             key='price_mode', format_func=lambda value: 'Price ($)' if value == 'Source units' else value,
             help='Indexed to 100 starts each company at 100 on its first available date in this range, so percentage changes are comparable even when share prices differ. Price ($) shows adjusted closing prices in dollars.')
    price_field = 'normalized' if st.session_state.price_mode == 'Indexed to 100' else 'adj_close'
    price_title = 'Indexed to 100' if price_field == 'normalized' else 'Adjusted price ($)'
    price_key = f"price_{state['start']}_{state['end']}_{'_'.join(state['companies'])}_{price_field}"
    price_figure = figure(results, price_field, price_title, state['start'], state['end'], state['focus'], 390)
    if state.get('selected_point'):
        symbol, day = state['selected_point']
        selected_result = next((result for result in results if result['symbol'] == symbol), None)
        selected_observation = next((point for point in selected_result['series'] if point['date'] == day), None) if selected_result else None
        if selected_observation and selected_observation.get(price_field) is not None:
            from plotly.graph_objects import Scatter
            color = COLORS[symbol]
            price_figure.add_trace(Scatter(x=[day], y=[selected_observation[price_field]], mode='markers',
                                           name=f'Selected · {symbol}', showlegend=False,
                                           marker=dict(size=13, symbol='circle-open', color=color,
                                                       line=dict(color='#18252D', width=2))))
    price_figure.update_layout(clickmode='event+select')
    if any(result['n_prices'] for result in results):
        st.plotly_chart(price_figure, key=price_key,
                        on_select=lambda key=price_key: chart_selected(key),
                        selection_mode=['points', 'box'], width='stretch',
                        config={'displayModeBar': False})
        st.caption('Click a point to focus its company and date in Event evidence. Drag across dates to change the shared interval.')
    else:
        st.info('No observed prices in this period.')

# 3. Trading activity and full history stay directly below price performance.
st.divider()
trading_panel = st.expander(
    'Trading activity & full history', key='trading_panel', on_change='rerun',
)
if trading_panel.open:
    with trading_panel:
        st.radio(
            'Volume display', ['Shares', 'Relative volume'], horizontal=True, key='volume_mode',
            help=('Shares is the number of shares traded in a session. Relative volume divides that '
                  'session’s shares by the average of the preceding 20 observed sessions; 1× means typical volume.'),
        )
        volume_field = 'volume' if st.session_state.volume_mode == 'Shares' else 'relative_volume'
        volume_title = 'Volume (shares)' if volume_field == 'volume' else 'Relative volume (×)'
        volume_figure = figure(results, volume_field, volume_title, state['start'], state['end'], state['focus'], 300)
        st.plotly_chart(volume_figure, key=f"volume_{price_key}_{volume_field}", width='stretch',
                        config={'displayModeBar': False})

        history_results = analyze(prices, state['companies'], meta['min_date'], meta['cutoff'])
        history_figure = figure(history_results, 'normalized', 'Full-history index', meta['min_date'], meta['cutoff'],
                                state['focus'], 280)
        history_figure.add_vrect(x0=state['start'], x1=state['end'], fillcolor='#245A81', opacity=.12, line_width=0)
        history_key = f"history_{'_'.join(state['companies'])}"
        st.plotly_chart(history_figure, key=history_key,
                        on_select=lambda key=history_key: chart_selected(key),
                        selection_mode='box', width='stretch', config={'displayModeBar': False})
        st.caption('Full-history indexed prices use each company’s first available observation as 100.')
        st.session_state.setdefault('navigator', (date.fromisoformat(state['start']), date.fromisoformat(state['end'])))
        st.slider('Shared date navigator', min_value=date.fromisoformat(meta['min_date']),
                  max_value=date.fromisoformat(meta['cutoff']), key='navigator', format='YYYY-MM-DD',
                  on_change=lambda: change_range(*st.session_state.navigator, snap=True))
        with st.expander('Data coverage and metric notes', expanded=False):
            for kind, identity in meta['identity'].items():
                st.write(f"{kind.capitalize()}: {identity['shape'][0]:,} records · {identity['first_date']} through {identity['last_date']}")
            st.write('Interval return uses actual first and last interval prices. Daily volatility is the sample standard deviation of adjacent observed-session returns. Missing values are not replaced by zero. The historical source does not establish event causation or verified total shareholder returns.')

# 4. Event evidence follows trading activity and full history.
with st.container(border=True, key='evidence_panel'):
    st.subheader('Event evidence')
    focus_controls = st.columns([2, 3, 2])
    focus_controls[0].selectbox('Company', state['companies'], key='focus_company',
                                on_change=focus_company)
    focus_controls[1].pills('Scope', ['Selected date', 'Select a date', 'Select an interval'],
                            key='evidence_scope_choice', selection_mode='single', width='stretch',
                            on_change=change_evidence_scope)
    scope_choice = st.session_state.evidence_scope_choice
    state['scope'] = 'Selected interval' if scope_choice == 'Select an interval' else 'Selected date'
    if scope_choice == 'Select an interval':
        focus_controls[2].date_input('Select an interval', min_value=date.fromisoformat(meta['min_date']),
                                      max_value=date.fromisoformat(meta['cutoff']),
                                      key='evidence_interval_input', on_change=apply_evidence_interval)
    elif scope_choice == 'Select a date':
        focus_controls[2].date_input('Select a date', min_value=date.fromisoformat(state['start']),
                                      max_value=date.fromisoformat(state['end']), key='focus_date_input',
                                      on_change=lambda: focus_date(str(st.session_state.focus_date_input)))
    else:
        focus_controls[2].markdown(
            f'<div class="scope-date-pill">Selected date · {state["focus_date"]}</div>',
            unsafe_allow_html=True,
        )

    suggestions = build_suggested_dates(focused_result, tables['news'])
    if suggestions:
        with st.container(border=True, key='suggested_dates_panel'):
            st.markdown('**Suggested event dates**')
            st.caption('Choose a suggestion to focus its price move and matching news.')
            point_by_label = {
                f"{point['date']} · {point['daily_return']:+.1%}": point
                for point in suggestions
            }
            suggestion_key = f"suggested_event_date_{state['focus']}_{state['start']}_{state['end']}"
            st.pills('Suggested dates', list(point_by_label), key=suggestion_key,
                     selection_mode='single', label_visibility='collapsed', width='stretch',
                     on_change=choose_suggested_date, args=(suggestion_key, point_by_label))
    else:
        st.caption('No suggested news dates are available for this company and interval.')

    current_point = price_summary(focused_result, state['focus_date'])
    if state['scope'] == 'Selected interval':
        st.markdown(f"**{state['focus']} · {state['start']} – {state['end']} · {'N/A' if focused_return is None else f'{focused_return:+.1%}'} period return**")
        st.caption(f"{focused_result['n_prices']:,} price observations.")
    elif current_point and current_point['daily_return'] is not None:
        st.markdown(f"**{state['focus']} · {state['focus_date']} · {current_point['daily_return']:+.1%} daily move**")
    else:
        st.markdown(f"**{state['focus']} · {state['focus_date']}**")
    if state['scope'] == 'Selected interval':
        render_interval_news(tables['news'], suggestions)
    else:
        render_selected_news(tables['news'], state['focus_date'])
    render_filing_evidence()

# 5. Company comparison appears second to last, in a fixed order.
with st.container(border=True, key='comparison_panel'):
    st.subheader('Company comparison')
    sort_columns = st.columns([2, 1])
    sort_columns[0].selectbox('Sort by', list(METRICS), key='sort_metric',
                              on_change=lambda: st.session_state.update(sort_direction='Descending'))
    sort_columns[1].selectbox('Order', ['Descending', 'Ascending'], key='sort_direction')
    ordered = sorted_metrics(results, METRICS[st.session_state.sort_metric],
                             st.session_state.sort_direction == 'Descending')
    table = pd.DataFrame([dict(Company=result['symbol'], **{
        'Interval return': result['period_return'] * 100 if result['period_return'] is not None else None,
        'Daily volatility': result['daily_volatility'] * 100 if result['daily_volatility'] is not None else None,
        'Average daily volume': result['average_daily_volume'],
        'Maximum drawdown': result['max_drawdown'] * 100 if result['max_drawdown'] is not None else None,
        'Observations': result['n_prices'],
    }) for result in ordered])
    styled = table.style.format({'Interval return': '{:+.2f}%', 'Daily volatility': '{:.2f}%',
                                'Average daily volume': '{:,.0f}', 'Maximum drawdown': '{:.2f}%'}, na_rep='N/A')
    styled = styled.map(lambda symbol: f'color:{COLORS[symbol]};font-weight:600', subset=['Company'])
    table_key = 'comparison_' + '_'.join(result['symbol'] for result in ordered)
    st.session_state['_comparison_table_key'] = table_key
    focus_row = next((i for i, symbol in enumerate(table['Company']) if symbol == state['focus']), None)
    st.dataframe(
        styled, hide_index=True, width='stretch', height=300,
        key=table_key,
        on_select=lambda: focus_comparison_row(table_key, table['Company'].tolist()),
        selection_mode='single-row',
        selection_default={
            'selection': {'rows': [focus_row], 'columns': [], 'cells': []}
        } if focus_row is not None else None,
        column_config={
            'Company': st.column_config.TextColumn('Company', help='Company ticker.', width='small', pinned=True),
            'Interval return': st.column_config.NumberColumn(
                'Interval return', help='Percent change from the first to last observed price in the selected date range.', width='medium'),
            'Daily volatility': st.column_config.NumberColumn(
                'Daily volatility', help='Sample standard deviation of daily returns; higher values mean larger day-to-day swings.', width='medium'),
            'Average daily volume': st.column_config.NumberColumn(
                'Average daily volume', help='Average number of shares traded per observed session in the selected date range.', width='large'),
            'Maximum drawdown': st.column_config.NumberColumn(
                'Maximum drawdown', help='Largest peak-to-trough decline within the selected date range.', width='medium'),
            'Observations': st.column_config.NumberColumn(
                'Observations', help='Number of observed price sessions in the selected date range.', width='small'),
        },
    )
    st.caption('Select a company row to focus its evidence. Click a column heading to sort the comparison.')

# 6. Optional research picks at the bottom.
st.divider()
with st.expander('Save research picks · Optional', expanded=True):
    st.caption('Keep up to two companies for deeper research, then export them as a CSV.')
    company_names = {
        'AAPL': 'Apple', 'MSFT': 'Microsoft', 'GOOGL': 'Google', 'AMZN': 'Amazon',
        'NVDA': 'NVIDIA', 'META': 'Meta', 'TSLA': 'Tesla',
    }
    candidate_col, add_col = st.columns([3, 1])
    candidate = candidate_col.selectbox(
        'Company', state['companies'], key='candidate', label_visibility='collapsed',
        format_func=lambda symbol: f'{symbol} · {company_names[symbol]}',
    )
    existing_symbols = {record['symbol'] for record in state['shortlist']}
    st.markdown('''<style>
    .st-key-add_research_pick button {background:#D7FA43;border:1px solid #C5E934;color:#243020;font-weight:700}
    .st-key-add_research_pick button:hover {background:#C8EF32;color:#243020;border-color:#B5DB24}
    </style>''', unsafe_allow_html=True)
    add_col.button('Add company', key='add_research_pick', on_click=add_to_shortlist,
                   args=(candidate, results), width='stretch', type='primary',
                   disabled=candidate in existing_symbols or len(state['shortlist']) >= 2)
    for snapshot in state['shortlist']:
        symbol = snapshot['symbol']
        st.markdown(f"**{symbol} · {company_names[symbol]}**")

        def remove_candidate(picked=symbol):
            state['shortlist'] = [record for record in state['shortlist'] if record['symbol'] != picked]

        st.button(f'Remove {symbol}', key=f'remove_{symbol}', on_click=remove_candidate)
    can_export = bool(state['shortlist'])
    st.download_button('Export CSV', data=export_csv(state['shortlist'], include_reason=False) if can_export else b'',
                       file_name='mag7_research_picks.csv', mime='text/csv', disabled=not can_export,
                       help='Add at least one company to enable the CSV export.')
