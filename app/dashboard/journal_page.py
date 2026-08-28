# app/dashboard/journal_page.py
# Trade Journal UI — all journal pages
# Imported by streamlit_app.py

import sys
import os

# Add project root to path FIRST before any other imports
sys.path.insert(
    0,
    os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__)
    )))
)

import streamlit as st
from datetime import datetime, date

from app.data.trade_journal import (
    create_trade,
    close_trade,
    delete_trade,
    get_open_trades,
    get_closed_trades,
    get_all_trades,
    get_journal_stats,
    SIGNAL_OPTIONS,
    PATTERN_OPTIONS,
    EXIT_REASONS,
    MISTAKE_OPTIONS,
)
from app.data.watchlist_loader import get_active_watchlist


# ============================================
# MAIN JOURNAL PAGE ROUTER
# ============================================
def render_journal(C: dict):
    """
    Main entry point for the journal section.
    Uses tabs to organize the four sub-pages.
    """

    tp = C['text_primary']
    ts = C['text_secondary']

    st.markdown(
        f'<div style="margin-bottom:20px;">'
        f'<h1 style="color:{tp};font-size:26px;'
        f'font-weight:800;margin:0;">'
        f'📓 Trade Journal</h1>'
        f'<p style="color:{ts};font-size:13px;'
        f'margin:4px 0 0 0;">'
        f'Record, track, and learn from every trade'
        f'</p></div>',
        unsafe_allow_html=True
    )

    # Four tabs
    tab1, tab2, tab3, tab4 = st.tabs([
        "📊 Overview",
        "➕ New Trade",
        "📋 Open Trades",
        "📈 History & Stats",
    ])

    with tab1:
        _render_overview(C)

    with tab2:
        _render_new_trade_form(C)

    with tab3:
        _render_open_trades(C)

    with tab4:
        _render_history_and_stats(C)


# ============================================
# TAB 1: OVERVIEW
# ============================================
def _render_overview(C: dict):
    """
    Quick snapshot of journal performance.
    Shows key stats at a glance.
    """

    stats = get_journal_stats()
    open_trades = get_open_trades()

    ag = C['accent_green']
    ar = C['accent_red']
    ay = C['accent_yellow']
    ab = C['accent_blue']
    ap = C['accent_purple']
    tp = C['text_primary']
    ts = C['text_secondary']
    tm = C['text_muted']
    bg = C['bg_card']
    bd = C['bg_border']

    if not stats['has_data'] and not open_trades:
        # Empty state
        st.markdown(
            f'<div style="text-align:center;padding:60px 20px;">'
            f'<div style="font-size:48px;margin-bottom:16px;">📓</div>'
            f'<div style="color:{tp};font-size:20px;'
            f'font-weight:700;margin-bottom:8px;">'
            f'Start Your Trade Journal</div>'
            f'<div style="color:{tm};font-size:14px;'
            f'max-width:400px;margin:0 auto;">'
            f'Record your first trade using the ➕ New Trade tab. '
            f'Every trade you record helps you understand '
            f'what actually works for you.'
            f'</div></div>',
            unsafe_allow_html=True
        )
        return

    # ---- KPI ROW ----
    c1, c2, c3, c4, c5 = st.columns(5)

    with c1:
        st.metric(
            "Total Trades",
            stats.get('total_trades', 0)
        )
    with c2:
        wr = stats.get('win_rate')
        st.metric(
            "Win Rate",
            f"{wr:.1f}%" if wr is not None else "—"
        )
    with c3:
        pnl = stats.get('total_pnl')
        if pnl is not None:
            st.metric(
                "Total P&L",
                f"${pnl:+,.2f}",
                delta_color="normal" if pnl >= 0 else "inverse"
            )
        else:
            st.metric("Total P&L", "—")
    with c4:
        open_count = stats.get('open_trades', len(open_trades))
        st.metric("Open Trades", open_count)
    with c5:
        avg_hold = stats.get('avg_hold_days')
        st.metric(
            "Avg Hold",
            f"{avg_hold:.0f}d" if avg_hold else "—"
        )

    st.markdown("<br>", unsafe_allow_html=True)

    left, right = st.columns(2, gap="large")

    # ---- OPEN TRADES SUMMARY ----
    with left:
        st.markdown(
            f'<p style="color:{ts};font-size:10px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:2px;margin-bottom:8px;">'
            f'OPEN POSITIONS</p>',
            unsafe_allow_html=True
        )

        if open_trades:
            for t in open_trades[:5]:
                ticker   = t['ticker']
                ep       = t['entry_price']
                ps       = t['position_size']
                ed       = t['entry_date']
                ed_str   = (
                    ed.strftime('%Y-%m-%d')
                    if ed else '—'
                )
                days_open = (
                    (datetime.now() - ed).days
                    if ed else 0
                )

                # Get current price for unrealized P&L
                try:
                    from app.data.market_data import get_latest_price
                    price_data = get_latest_price(ticker)
                    curr_price = (
                        price_data['close']
                        if price_data else None
                    )
                    if curr_price and t['shares']:
                        unreal_pnl = (
                            (curr_price - ep) * t['shares']
                        )
                        unreal_pct = (
                            (curr_price - ep) / ep * 100
                        )
                        pnl_color  = (
                            ag if unreal_pnl >= 0 else ar
                        )
                        pnl_str    = (
                            f"${unreal_pnl:+.2f} "
                            f"({unreal_pct:+.1f}%)"
                        )
                    else:
                        pnl_color = tm
                        pnl_str   = "—"
                except Exception:
                    pnl_color = tm
                    pnl_str   = "—"

                stop = t.get('stop_price')
                stop_str = f"Stop: ${stop:.2f}" if stop else ""

                st.markdown(
                    f'<div style="background:{bg};'
                    f'border:1px solid {bd};'
                    f'border-radius:8px;padding:12px;'
                    f'margin-bottom:6px;">'
                    f'<div style="display:flex;'
                    f'justify-content:space-between;'
                    f'align-items:center;">'
                    f'<div>'
                    f'<span style="color:{tp};font-size:15px;'
                    f'font-weight:800;">{ticker}</span>'
                    f'<span style="color:{tm};font-size:11px;'
                    f'margin-left:8px;">'
                    f'@ ${ep:.2f} | {ed_str} | {days_open}d'
                    f'</span>'
                    f'</div>'
                    f'<div style="color:{pnl_color};'
                    f'font-size:13px;font-weight:700;">'
                    f'{pnl_str}</div>'
                    f'</div>'
                    f'<div style="color:{tm};font-size:11px;'
                    f'margin-top:4px;">{stop_str}</div>'
                    f'</div>',
                    unsafe_allow_html=True
                )
        else:
            st.markdown(
                f'<div style="color:{tm};font-size:13px;'
                f'padding:20px;text-align:center;">'
                f'No open trades</div>',
                unsafe_allow_html=True
            )

    # ---- PERFORMANCE SUMMARY ----
    with right:
        st.markdown(
            f'<p style="color:{ts};font-size:10px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:2px;margin-bottom:8px;">'
            f'SETUP PERFORMANCE</p>',
            unsafe_allow_html=True
        )

        if stats['has_data']:
            # SMA alignment comparison
            items = [
                (
                    "Daily + Weekly Aligned",
                    stats.get('wr_both_bullish'),
                    stats.get('both_bull_count', 0),
                    ag
                ),
                (
                    "Daily Bullish Only",
                    stats.get('wr_daily_bullish'),
                    stats.get('daily_bull_count', 0),
                    ay
                ),
            ]

            for label, wr_val, count, color in items:
                if wr_val is not None and count >= 3:
                    bar_w = min(wr_val, 100)
                    st.markdown(
                        f'<div style="margin-bottom:10px;">'
                        f'<div style="display:flex;'
                        f'justify-content:space-between;">'
                        f'<span style="color:{ts};'
                        f'font-size:12px;">{label}</span>'
                        f'<span style="color:{color};'
                        f'font-size:12px;font-weight:700;">'
                        f'{wr_val:.0f}% ({count} trades)</span>'
                        f'</div>'
                        f'<div style="background:{bd};'
                        f'border-radius:3px;height:6px;'
                        f'margin-top:4px;">'
                        f'<div style="background:{color};'
                        f'border-radius:3px;height:6px;'
                        f'width:{bar_w:.0f}%;"></div>'
                        f'</div></div>',
                        unsafe_allow_html=True
                    )
                elif count < 3:
                    st.markdown(
                        f'<div style="color:{tm};'
                        f'font-size:12px;margin-bottom:8px;">'
                        f'{label}: Need {3-count} more trades'
                        f'</div>',
                        unsafe_allow_html=True
                    )

            # Signal stats
            sig_stats = stats.get('signal_stats', [])
            if sig_stats:
                st.markdown(
                    f'<p style="color:{ts};font-size:10px;'
                    f'font-weight:700;text-transform:uppercase;'
                    f'letter-spacing:2px;margin:14px 0 6px 0;">'
                    f'SIGNAL WIN RATES</p>',
                    unsafe_allow_html=True
                )
                for sig in sig_stats[:4]:
                    color = (
                        ag if sig['win_rate'] >= 60
                        else ay if sig['win_rate'] >= 45
                        else ar
                    )
                    st.markdown(
                        f'<div style="display:flex;'
                        f'justify-content:space-between;'
                        f'margin-bottom:4px;">'
                        f'<span style="color:{ts};'
                        f'font-size:12px;">'
                        f'{sig["label"][:35]}</span>'
                        f'<span style="color:{color};'
                        f'font-size:12px;font-weight:700;">'
                        f'{sig["win_rate"]:.0f}%</span>'
                        f'</div>',
                        unsafe_allow_html=True
                    )

            # Top mistakes
            mistakes = stats.get('top_mistakes', [])
            if mistakes:
                st.markdown(
                    f'<p style="color:{ts};font-size:10px;'
                    f'font-weight:700;text-transform:uppercase;'
                    f'letter-spacing:2px;margin:14px 0 6px 0;">'
                    f'TOP MISTAKES</p>',
                    unsafe_allow_html=True
                )
                for tag, count in mistakes:
                    label = MISTAKE_OPTIONS.get(tag, tag)
                    st.markdown(
                        f'<div style="display:flex;'
                        f'justify-content:space-between;'
                        f'margin-bottom:4px;">'
                        f'<span style="color:{ts};'
                        f'font-size:12px;">{label[:40]}</span>'
                        f'<span style="color:{ar};'
                        f'font-size:12px;font-weight:700;">'
                        f'{count}x</span>'
                        f'</div>',
                        unsafe_allow_html=True
                    )
        else:
            st.markdown(
                f'<div style="color:{tm};font-size:13px;">'
                f'Stats appear after closing your first trade.'
                f'</div>',
                unsafe_allow_html=True
            )


# ============================================
# TAB 2: NEW TRADE FORM
# ============================================
def _render_new_trade_form(C: dict):
    """
    Fast trade entry form.
    Target: under 60 seconds to fill in.
    """

    tp = C['text_primary']
    ts = C['text_secondary']
    tm = C['text_muted']

    st.markdown(
        f'<p style="color:{tm};font-size:12px;'
        f'margin-bottom:16px;">'
        f'Fill in what you know. '
        f'SMA context is auto-populated from the database.'
        f'</p>',
        unsafe_allow_html=True
    )

    # Get watchlist for ticker dropdown
    watchlist    = get_active_watchlist()
    ticker_list  = sorted([t['ticker'] for t in watchlist])

    with st.form("new_trade_form", clear_on_submit=True):

        # ---- SECTION 1: THE TRADE ----
        st.markdown(
            f'<p style="color:{ts};font-size:11px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:1px;margin-bottom:8px;">'
            f'THE TRADE</p>',
            unsafe_allow_html=True
        )

        c1, c2, c3 = st.columns([2, 1, 1])

        with c1:
            ticker = st.selectbox(
                "Ticker",
                ticker_list,
                help="Select from your watchlist"
            )

        with c2:
            direction = st.selectbox(
                "Direction",
                ["LONG", "SHORT"]
            )

        with c3:
            entry_date = st.date_input(
                "Entry Date",
                value=date.today()
            )

        c1, c2, c3, c4 = st.columns(4)

        with c1:
            entry_price = st.number_input(
                "Entry Price $",
                min_value=0.001,
                value=1.0,
                step=0.01,
                format="%.4f"
            )
        with c2:
            position_size = st.number_input(
                "Position Size $",
                min_value=1.0,
                value=1000.0,
                step=100.0,
                format="%.2f",
                help="Total dollar amount invested"
            )
        with c3:
            stop_price = st.number_input(
                "Stop Loss $",
                min_value=0.0,
                value=0.0,
                step=0.01,
                format="%.4f",
                help="0 = no stop set"
            )
        with c4:
            target_price = st.number_input(
                "Target $",
                min_value=0.0,
                value=0.0,
                step=0.01,
                format="%.4f",
                help="0 = no target set"
            )

        # Show calculated metrics preview
        if entry_price > 0 and position_size > 0:
            shares = position_size / entry_price
            risk_d = None
            rr     = None

            if stop_price > 0:
                if direction == 'LONG':
                    risk_per = entry_price - stop_price
                else:
                    risk_per = stop_price - entry_price
                if risk_per > 0:
                    risk_d = risk_per * shares
                    risk_p = (risk_per / entry_price) * 100

            if target_price > 0 and risk_d and risk_d > 0:
                if direction == 'LONG':
                    reward = (target_price - entry_price) * shares
                else:
                    reward = (entry_price - target_price) * shares
                rr = reward / risk_d

            preview_parts = [
                f"Shares: {shares:.4f}",
            ]
            if risk_d:
                preview_parts.append(
                    f"Risk: ${risk_d:.2f} ({risk_p:.1f}%)"
                )
            if rr:
                preview_parts.append(f"R/R: {rr:.1f}x")

            st.caption(" | ".join(preview_parts))

        st.markdown("---")

        # ---- SECTION 2: WHY I ENTERED ----
        st.markdown(
            f'<p style="color:{ts};font-size:11px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:1px;margin-bottom:8px;">'
            f'WHY I ENTERED</p>',
            unsafe_allow_html=True
        )

        # Signal checkboxes — displayed as columns
        signal_cols = st.columns(2)
        selected_signals = []

        signal_items = list(SIGNAL_OPTIONS.items())
        half         = len(signal_items) // 2 + len(signal_items) % 2

        for col_idx, col in enumerate(signal_cols):
            with col:
                start = col_idx * half
                end   = start + half
                for key, label in signal_items[start:end]:
                    if st.checkbox(label, key=f"sig_{key}"):
                        selected_signals.append(key)

        # Pattern dropdown
        pattern = st.selectbox(
            "Chart Pattern",
            list(PATTERN_OPTIONS.keys()),
            format_func=lambda x: PATTERN_OPTIONS[x]
        )

        st.markdown("---")

        # ---- SECTION 3: CONTEXT ----
        st.markdown(
            f'<p style="color:{ts};font-size:11px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:1px;margin-bottom:8px;">'
            f'CONTEXT</p>',
            unsafe_allow_html=True
        )

        c1, c2 = st.columns([1, 2])

        with c1:
            weekly_trend = st.selectbox(
                "Weekly Trend",
                ["bullish", "neutral", "bearish"],
                help="Your assessment of the weekly trend"
            )

        with c2:
            note = st.text_input(
                "One-line note (optional)",
                placeholder=(
                    "e.g. Breakout after 3-week base, "
                    "crypto sector strength"
                )
            )

        tv_url = st.text_input(
            "TradingView Chart URL (optional)",
            placeholder="https://www.tradingview.com/x/..."
        )

        # ---- SUBMIT ----
        submitted = st.form_submit_button(
            "💾 Record Trade",
            use_container_width=True,
            type="primary"
        )

        if submitted:
            if not ticker:
                st.error("Select a ticker")
            elif entry_price <= 0:
                st.error("Enter a valid entry price")
            elif position_size <= 0:
                st.error("Enter position size")
            else:
                entry_dt = datetime.combine(
                    entry_date, datetime.min.time()
                )
                stop_val   = stop_price if stop_price > 0 else None
                target_val = (
                    target_price if target_price > 0 else None
                )
                tv_val     = tv_url.strip() if tv_url else None
                note_val   = note.strip() if note else None

                result = create_trade(
                    ticker=ticker,
                    direction=direction,
                    entry_date=entry_dt,
                    entry_price=entry_price,
                    position_size=position_size,
                    stop_price=stop_val,
                    target_price=target_val,
                    signal_tags=(
                        selected_signals
                        if selected_signals else None
                    ),
                    pattern_tag=(
                        pattern if pattern != 'none' else None
                    ),
                    weekly_trend=weekly_trend,
                    note=note_val,
                    tradingview_url=tv_val,
                )

                if result['success']:
                    st.success(
                        f"✅ {result['message']}"
                    )
                else:
                    st.error(f"❌ {result['error']}")


# ============================================
# TAB 3: OPEN TRADES
# ============================================
def _render_open_trades(C: dict):
    """
    Shows all open trades with unrealized P&L.
    Provides close trade button for each.
    """

    from app.data.market_data import get_latest_price

    ag = C['accent_green']
    ar = C['accent_red']
    ay = C['accent_yellow']
    ab = C['accent_blue']
    tp = C['text_primary']
    ts = C['text_secondary']
    tm = C['text_muted']
    bg = C['bg_card']
    bd = C['bg_border']

    open_trades = get_open_trades()

    if not open_trades:
        st.markdown(
            f'<div style="color:{tm};text-align:center;'
            f'padding:40px;">No open trades</div>',
            unsafe_allow_html=True
        )
        return

    st.markdown(
        f'<p style="color:{ts};font-size:12px;'
        f'margin-bottom:12px;">'
        f'{len(open_trades)} open position(s)</p>',
        unsafe_allow_html=True
    )

    for trade in open_trades:
        ticker    = trade['ticker']
        ep        = trade['entry_price']
        ps        = trade['position_size']
        shares    = trade['shares']
        stop      = trade['stop_price']
        target    = trade['target_price']
        ed        = trade['entry_date']
        ed_str    = ed.strftime('%Y-%m-%d') if ed else '—'
        days_open = (datetime.now() - ed).days if ed else 0
        trade_id  = trade['id']

        # Get current price
        try:
            price_data = get_latest_price(ticker)
            curr       = (
                price_data['close'] if price_data else None
            )
        except Exception:
            curr = None

        # Unrealized P&L
        if curr and shares:
            if trade['direction'] == 'LONG':
                unreal = (curr - ep) * shares
                unreal_pct = (curr - ep) / ep * 100
            else:
                unreal = (ep - curr) * shares
                unreal_pct = (ep - curr) / ep * 100
            pnl_color = ag if unreal >= 0 else ar
            pnl_str   = (
                f"${unreal:+.2f} ({unreal_pct:+.1f}%)"
            )
        else:
            pnl_color = tm
            pnl_str   = "—"

        # Signal tags display
        sig_tags = trade.get('signal_tags', [])
        sig_str  = (
            " | ".join(
                SIGNAL_OPTIONS.get(s, s)
                for s in sig_tags
            )
            if sig_tags else "—"
        )

        with st.expander(
            f"{ticker} — {trade['direction']} @ "
            f"${ep:.2f} | {ed_str} ({days_open}d) | "
            f"{pnl_str}",
            expanded=False
        ):
            # Trade details
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                curr_str = (
                    f"${curr:.2f}" if curr else "—"
                )
                st.metric("Current Price", curr_str)
            with c2:
                st.metric(
                    "Stop Loss",
                    f"${stop:.2f}" if stop else "—"
                )
            with c3:
                st.metric(
                    "Target",
                    f"${target:.2f}" if target else "—"
                )
            with c4:
                st.metric(
                    "Position",
                    f"${ps:,.2f}"
                )

            # SMA context at entry
            d_align = trade.get('sma_daily', '—')
            w_align = trade.get('sma_weekly', '—')
            vs20    = trade.get('price_vs_sma20')
            vs20_str = (
                f"{vs20:+.1f}%" if vs20 is not None else "—"
            )

            st.caption(
                f"Entry context — "
                f"Daily: {d_align} | "
                f"Weekly: {w_align} | "
                f"vs SMA20: {vs20_str}"
            )

            # Signals and pattern
            if sig_str != "—":
                st.caption(f"Signals: {sig_str}")

            pat = trade.get('pattern_tag')
            if pat:
                st.caption(
                    f"Pattern: "
                    f"{PATTERN_OPTIONS.get(pat, pat)}"
                )

            # Note
            note = trade.get('note')
            if note:
                st.markdown(
                    f'<div style="color:{ts};font-size:12px;'
                    f'padding:8px;background:{bg};'
                    f'border-radius:6px;margin:6px 0;">'
                    f'📝 {note}</div>',
                    unsafe_allow_html=True
                )

            # TradingView URL
            tv_url = trade.get('tradingview_url')
            if tv_url:
                st.markdown(
                    f'<a href="{tv_url}" target="_blank" '
                    f'style="color:{ab};font-size:12px;">'
                    f'📊 View Entry Chart →</a>',
                    unsafe_allow_html=True
                )

            st.markdown("---")

            # ---- CLOSE TRADE FORM ----
            st.markdown(
                f'<p style="color:{ts};font-size:11px;'
                f'font-weight:700;text-transform:uppercase;'
                f'letter-spacing:1px;">CLOSE THIS TRADE</p>',
                unsafe_allow_html=True
            )

            with st.form(
                f"close_form_{trade_id}",
                clear_on_submit=True
            ):
                cc1, cc2, cc3 = st.columns(3)

                with cc1:
                    exit_date_val = st.date_input(
                        "Exit Date",
                        value=date.today(),
                        key=f"ed_{trade_id}"
                    )
                with cc2:
                    exit_price_val = st.number_input(
                        "Exit Price $",
                        min_value=0.001,
                        value=float(curr) if curr else ep,
                        step=0.01,
                        format="%.4f",
                        key=f"ep_{trade_id}"
                    )
                with cc3:
                    exit_reason_val = st.selectbox(
                        "Exit Reason",
                        list(EXIT_REASONS.keys()),
                        format_func=lambda x: EXIT_REASONS[x],
                        key=f"er_{trade_id}"
                    )

                # Mistake checkboxes
                st.markdown(
                    f'<p style="color:{tm};font-size:11px;'
                    f'margin:8px 0 4px 0;">'
                    f'Any mistakes? (optional)</p>',
                    unsafe_allow_html=True
                )

                mistake_cols = st.columns(2)
                selected_mistakes = []
                mistake_items = list(MISTAKE_OPTIONS.items())
                m_half = (
                    len(mistake_items) // 2
                    + len(mistake_items) % 2
                )

                for col_idx, col in enumerate(mistake_cols):
                    with col:
                        start = col_idx * m_half
                        end   = start + m_half
                        for key, label in (
                            mistake_items[start:end]
                        ):
                            if st.checkbox(
                                label,
                                key=f"m_{trade_id}_{key}"
                            ):
                                selected_mistakes.append(key)

                exit_note = st.text_input(
                    "Exit note (optional)",
                    placeholder="What happened?",
                    key=f"en_{trade_id}"
                )

                if st.form_submit_button(
                    "✅ Close Trade",
                    use_container_width=True
                ):
                    exit_dt = datetime.combine(
                        exit_date_val,
                        datetime.min.time()
                    )
                    result = close_trade(
                        trade_id=trade_id,
                        exit_date=exit_dt,
                        exit_price=exit_price_val,
                        exit_reason=exit_reason_val,
                        mistake_tags=(
                            selected_mistakes
                            if selected_mistakes else None
                        ),
                        note_addition=(
                            exit_note.strip()
                            if exit_note else None
                        )
                    )

                    if result['success']:
                        pnl = result['pnl_dollars']
                        res = result['result']
                        color = (
                            ag if res == 'WIN' else
                            ar if res == 'LOSS' else
                            ay
                        )
                        st.markdown(
                            f'<div style="color:{color};'
                            f'font-size:16px;'
                            f'font-weight:800;">'
                            f'{res}: ${pnl:+.2f}</div>',
                            unsafe_allow_html=True
                        )
                        st.rerun()
                    else:
                        st.error(f"❌ {result['error']}")

            # Delete button (for data entry mistakes)
            with st.expander("⚠️ Delete this entry"):
                st.caption(
                    "Only use this if you made a data "
                    "entry mistake. This cannot be undone."
                )
                if st.button(
                    "🗑️ Delete Trade Entry",
                    key=f"del_{trade_id}",
                    type="secondary"
                ):
                    result = delete_trade(trade_id)
                    if result['success']:
                        st.success("Trade deleted")
                        st.rerun()


# ============================================
# TAB 4: HISTORY AND STATS
# ============================================
def _render_history_and_stats(C: dict):
    """
    Shows full trade history table and
    detailed performance statistics.
    """

    import pandas as pd

    ag = C['accent_green']
    ar = C['accent_red']
    ay = C['accent_yellow']
    ab = C['accent_blue']
    tp = C['text_primary']
    ts = C['text_secondary']
    tm = C['text_muted']
    bg = C['bg_card']
    bd = C['bg_border']

    stats  = get_journal_stats()
    closed = get_closed_trades(limit=200)

    if not closed:
        st.markdown(
            f'<div style="color:{tm};text-align:center;'
            f'padding:40px;">No closed trades yet.</div>',
            unsafe_allow_html=True
        )
        return

    # ---- PERFORMANCE STATS ----
    st.markdown(
        f'<p style="color:{ts};font-size:10px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:2px;margin-bottom:12px;">'
        f'PERFORMANCE SUMMARY</p>',
        unsafe_allow_html=True
    )

    c1, c2, c3, c4, c5, c6 = st.columns(6)

    wr   = stats.get('win_rate', 0)
    awp  = stats.get('avg_win_pct', 0)
    alp  = stats.get('avg_loss_pct', 0)
    pnl  = stats.get('total_pnl', 0)
    wins = stats.get('wins', 0)
    loss = stats.get('losses', 0)

    with c1: st.metric("Win Rate",   f"{wr:.1f}%")
    with c2: st.metric("Wins",       wins)
    with c3: st.metric("Losses",     loss)
    with c4: st.metric("Avg Win",    f"{awp:+.1f}%")
    with c5: st.metric("Avg Loss",   f"{alp:+.1f}%")
    with c6:
        if pnl is not None:
            st.metric("Total P&L", f"${pnl:+,.2f}")

    st.markdown("---")

    # ---- SMA ANALYSIS ----
    st.markdown(
        f'<p style="color:{ts};font-size:10px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:2px;margin-bottom:8px;">'
        f'DOES WEEKLY ALIGNMENT MATTER FOR YOU?</p>',
        unsafe_allow_html=True
    )

    wr_both = stats.get('wr_both_bullish')
    wr_day  = stats.get('wr_daily_bullish')
    c_both  = stats.get('both_bull_count', 0)
    c_day   = stats.get('daily_bull_count', 0)

    col1, col2 = st.columns(2)

    with col1:
        val = (
            f"{wr_both:.1f}% ({c_both} trades)"
            if wr_both and c_both >= 3
            else f"Need {max(0, 3-c_both)} more trades"
        )
        st.metric(
            "Daily + Weekly Bullish",
            val
        )
    with col2:
        val = (
            f"{wr_day:.1f}% ({c_day} trades)"
            if wr_day and c_day >= 3
            else f"Need {max(0, 3-c_day)} more trades"
        )
        st.metric(
            "Daily Bullish Only",
            val
        )

    # Signal stats
    sig_stats = stats.get('signal_stats', [])
    if sig_stats:
        st.markdown("---")
        st.markdown(
            f'<p style="color:{ts};font-size:10px;'
            f'font-weight:700;text-transform:uppercase;'
            f'letter-spacing:2px;margin-bottom:8px;">'
            f'WHICH SIGNALS WORK BEST FOR YOU?</p>',
            unsafe_allow_html=True
        )

        for sig in sig_stats:
            color = (
                ag if sig['win_rate'] >= 60
                else ay if sig['win_rate'] >= 45
                else ar
            )
            bar_w = min(sig['win_rate'], 100)
            st.markdown(
                f'<div style="margin-bottom:8px;">'
                f'<div style="display:flex;'
                f'justify-content:space-between;">'
                f'<span style="color:{ts};font-size:13px;">'
                f'{sig["label"]}</span>'
                f'<span style="color:{color};'
                f'font-size:13px;font-weight:700;">'
                f'{sig["win_rate"]:.0f}% '
                f'({sig["count"]} trades)</span>'
                f'</div>'
                f'<div style="background:{bd};'
                f'border-radius:3px;height:5px;'
                f'margin-top:3px;">'
                f'<div style="background:{color};'
                f'border-radius:3px;height:5px;'
                f'width:{bar_w:.0f}%;"></div>'
                f'</div></div>',
                unsafe_allow_html=True
            )

    st.markdown("---")

    # ---- TRADE HISTORY TABLE ----
    st.markdown(
        f'<p style="color:{ts};font-size:10px;'
        f'font-weight:700;text-transform:uppercase;'
        f'letter-spacing:2px;margin-bottom:8px;">'
        f'TRADE HISTORY</p>',
        unsafe_allow_html=True
    )

    rows = []
    for t in closed:
        ed   = t['entry_date']
        xd   = t['exit_date']
        rows.append({
            'Date':     ed.strftime('%Y-%m-%d') if ed else '—',
            'Ticker':   t['ticker'],
            'Dir':      t['direction'],
            'Entry':    f"${t['entry_price']:.2f}",
            'Exit':     (
                f"${t['exit_price']:.2f}"
                if t['exit_price'] else '—'
            ),
            'P&L $':    (
                f"${t['pnl_dollars']:+.2f}"
                if t['pnl_dollars'] is not None else '—'
            ),
            'P&L %':    (
                f"{t['pnl_pct']:+.1f}%"
                if t['pnl_pct'] is not None else '—'
            ),
            'R/R':      (
                f"{t['rr_actual']:+.1f}x"
                if t['rr_actual'] is not None else '—'
            ),
            'Result':   t['result'] or '—',
            'Days':     t['holding_days'] or '—',
            'D SMA':    t['sma_daily'] or '—',
            'W SMA':    t['sma_weekly'] or '—',
        })

    if rows:
        df = pd.DataFrame(rows)

        def color_result(val):
            v = str(val)
            if v == 'WIN':
                return f'color:{ag};font-weight:700'
            if v == 'LOSS':
                return f'color:{ar};font-weight:700'
            if v == 'BREAKEVEN':
                return f'color:{ay};font-weight:700'
            return ''

        def color_pnl(val):
            v = str(val)
            if v == '—':
                return f'color:{tm}'
            try:
                n = float(
                    v.replace('%','').replace('+','')
                     .replace('$','').replace(',','')
                )
                if n > 0: return f'color:{ag};font-weight:600'
                if n < 0: return f'color:{ar};font-weight:600'
            except Exception:
                pass
            return ''

        def color_align(val):
            v = str(val).lower()
            if 'bullish' in v:
                return f'color:{ag};font-weight:600'
            if 'bearish' in v:
                return f'color:{ar};font-weight:600'
            return f'color:{tm}'

        styled = (
            df.style
            .map(color_result, subset=['Result'])
            .map(color_pnl,    subset=['P&L $', 'P&L %', 'R/R'])
            .map(color_align,  subset=['D SMA', 'W SMA'])
            .set_properties(**{
                'background-color': bg,
                'color':            tp,
                'border-color':     bd,
                'font-size':        '12px',
            })
            .set_table_styles([{
                'selector': 'thead th',
                'props': [
                    ('background-color', bg),
                    ('color',            ts),
                    ('font-size',        '11px'),
                    ('text-transform',   'uppercase'),
                    ('letter-spacing',   '1px'),
                    ('border-bottom',
                     f'2px solid {bd}'),
                ]
            }])
        )

        st.dataframe(
            styled,
            use_container_width=True,
            hide_index=True,
            height=400
        )