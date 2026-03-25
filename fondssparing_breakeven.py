#!/usr/bin/env python3
"""
Interaktiv TUI-applikasjon for å finne det tidspunktet der fondssparing
(netto etter skatt) har nådd ein verdi som er lik restlånet.

Simulerer lånenedbetaling og fondssparing parallelt. Breakeven er
månaden der fondsverdien (netto) >= restlånet på same tidspunkt.

Les låneparametrar frå nedbetalingsplan.json.
"""

import curses
import json
import os

# ── Standardverdiar ──
DEFAULT_MONTHLY_SAVING = "5000"
DEFAULT_FUND_RETURN_PCT = "8"
DEFAULT_TAX_RATE_PCT = "37.84"


def format_kr(amount):
    """Formater beløp med mellomrom som tusenskille."""
    if amount < 0:
        return f"-{format_kr(-amount)}"
    s = str(int(round(amount)))
    parts = []
    while s:
        parts.append(s[-3:])
        s = s[:-3]
    return " ".join(reversed(parts))


def load_plan(filepath):
    """Last nedbetalingsplan frå JSON-fil."""
    with open(filepath, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data["nedbetalingsplan"]


def find_annual_rate(start_balance, monthly_payment, target_interest):
    """Finn årleg rente via binærsøk som gjev riktig total rentekostnad."""
    low, high = 0.01, 0.15
    for _ in range(200):
        mid = (low + high) / 2
        _, interest = simulate_loan(start_balance, mid, monthly_payment, 600)
        if interest < target_interest:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def simulate_loan(balance, annual_rate, monthly_payment, max_months=1200):
    """Simuler lånenedbetaling. Returner (tal_månader, total_rente)."""
    monthly_rate = annual_rate / 12
    total_interest = 0.0
    months = 0
    b = float(balance)
    while b > 0.50 and months < max_months:
        interest = b * monthly_rate
        total_interest += interest
        principal = monthly_payment - interest
        if principal <= 0:
            return (float('inf'), float('inf'))
        if b - principal <= 0:
            months += 1
            b = 0
        else:
            b -= principal
            months += 1
    return (months, total_interest)


def derive_loan_params(plan):
    """Utled låneparametrar frå nedbetalingsplanen."""
    monthly = plan["månedlig"]
    totals = plan["totalt"]
    start_balance = monthly[0]["restgjeld"] + monthly[0]["avdrag"]
    monthly_payment = monthly[0]["aBetale"] - monthly[0]["omkostninger"]
    original_total_interest = totals["renter"]
    annual_rate = find_annual_rate(start_balance, monthly_payment, original_total_interest)
    orig_months, _ = simulate_loan(start_balance, annual_rate, monthly_payment)
    return {
        "start_balance": start_balance,
        "monthly_payment": monthly_payment,
        "annual_rate": annual_rate,
        "original_months": orig_months,
    }


def find_breakeven(monthly_saving, annual_return, tax_rate, loan_params, max_months=12000):
    """
    Simuler fondssparing og lånenedbetaling parallelt.
    Breakeven = månaden der fondsverdi (netto etter skatt) >= restlån.

    Returner dict med breakeven-info, eller None om ikkje nådd.
    """
    if monthly_saving <= 0:
        return None

    monthly_fund_return = (1 + annual_return) ** (1 / 12) - 1
    monthly_loan_rate = loan_params["annual_rate"] / 12

    fund_value = 0.0
    total_invested = 0.0
    loan_balance = float(loan_params["start_balance"])
    monthly_payment = loan_params["monthly_payment"]

    for month in range(1, max_months + 1):
        # Fondssparing
        total_invested += monthly_saving
        fund_value = (fund_value + monthly_saving) * (1 + monthly_fund_return)

        gain = fund_value - total_invested
        tax = gain * tax_rate if gain > 0 else 0
        net_value = fund_value - tax

        # Lånenedbetaling
        if loan_balance > 0.50:
            interest = loan_balance * monthly_loan_rate
            principal = monthly_payment - interest
            if principal <= 0:
                pass  # Renta er for høg, lånet veks
            elif loan_balance - principal <= 0:
                loan_balance = 0
            else:
                loan_balance -= principal

        if net_value >= loan_balance:
            return {
                "months": month,
                "total_invested": total_invested,
                "fund_value_gross": fund_value,
                "gain": gain,
                "tax": tax,
                "net_value": net_value,
                "remaining_loan": loan_balance,
            }

    return None


def simulate_parallel_at_month(monthly_saving, annual_return, tax_rate, loan_params, num_months):
    """
    Simuler fond og lån parallelt etter eit gitt tal månader.
    """
    if num_months <= 0:
        return {
            "fund_value_gross": 0,
            "total_invested": 0,
            "gain": 0,
            "tax": 0,
            "net_value": 0,
            "remaining_loan": loan_params["start_balance"],
        }

    monthly_fund_return = (1 + annual_return) ** (1 / 12) - 1
    monthly_loan_rate = loan_params["annual_rate"] / 12

    fund_value = 0.0
    total_invested = 0.0
    loan_balance = float(loan_params["start_balance"])
    monthly_payment = loan_params["monthly_payment"]

    for _ in range(int(num_months)):
        # Fondssparing
        if monthly_saving > 0:
            total_invested += monthly_saving
            fund_value = (fund_value + monthly_saving) * (1 + monthly_fund_return)

        # Lånenedbetaling
        if loan_balance > 0.50:
            interest = loan_balance * monthly_loan_rate
            principal = monthly_payment - interest
            if principal > 0:
                if loan_balance - principal <= 0:
                    loan_balance = 0
                else:
                    loan_balance -= principal

    gain = fund_value - total_invested
    tax = gain * tax_rate if gain > 0 else 0
    net_value = fund_value - tax

    return {
        "fund_value_gross": fund_value,
        "total_invested": total_invested,
        "gain": gain,
        "tax": tax,
        "net_value": net_value,
        "remaining_loan": loan_balance,
    }


def find_milestone(monthly_saving, annual_return, tax_rate, loan_params, fraction, max_months=12000):
    """
    Finn månaden der fond netto dekker 'fraction' (0.0–1.0) av restlånet.
    Returner månadsnummer, eller None om ikkje nådd.
    """
    if monthly_saving <= 0:
        return None

    monthly_fund_return = (1 + annual_return) ** (1 / 12) - 1
    monthly_loan_rate = loan_params["annual_rate"] / 12

    fund_value = 0.0
    total_invested = 0.0
    loan_balance = float(loan_params["start_balance"])
    monthly_payment = loan_params["monthly_payment"]

    for month in range(1, max_months + 1):
        total_invested += monthly_saving
        fund_value = (fund_value + monthly_saving) * (1 + monthly_fund_return)

        gain = fund_value - total_invested
        tax = gain * tax_rate if gain > 0 else 0
        net_value = fund_value - tax

        if loan_balance > 0.50:
            interest = loan_balance * monthly_loan_rate
            principal = monthly_payment - interest
            if principal > 0:
                if loan_balance - principal <= 0:
                    loan_balance = 0
                else:
                    loan_balance -= principal

        target = loan_balance * fraction
        if net_value >= target:
            return month

    return None


def months_to_str(m):
    """Konverter månader til 'X år og Y md' format."""
    if m is None or m == float('inf') or m >= 12000:
        return "Vert aldri nådd"
    m = int(m)
    years = m // 12
    remaining = m % 12
    if years == 0:
        return f"{remaining} md"
    elif remaining == 0:
        return f"{years} år"
    else:
        return f"{years} år og {remaining} md"


def safe_addstr(stdscr, y, x, text, attr=0):
    """Skriv tekst til skjerm utan å krasje ved kantar."""
    try:
        height, width = stdscr.getmaxyx()
        if y < 0 or y >= height or x < 0 or x >= width:
            return
        max_len = width - x - 1
        if max_len <= 0:
            return
        stdscr.addnstr(y, x, text, max_len, attr)
    except curses.error:
        pass


def draw_bar(stdscr, y, x, bar_width, fraction, label, color_filled, color_empty):
    """Teikn ein progressbar."""
    filled = int(bar_width * min(max(fraction, 0), 1.0))
    empty = bar_width - filled
    safe_addstr(stdscr, y, x, "█" * filled, color_filled)
    safe_addstr(stdscr, y, x + filled, "░" * empty, color_empty)
    safe_addstr(stdscr, y, x + bar_width + 1, label)


def main(stdscr):
    curses.curs_set(1)
    curses.start_color()
    curses.use_default_colors()
    curses.init_pair(1, curses.COLOR_CYAN, -1)
    curses.init_pair(2, curses.COLOR_GREEN, -1)
    curses.init_pair(3, curses.COLOR_WHITE, -1)
    curses.init_pair(4, curses.COLOR_YELLOW, -1)
    curses.init_pair(5, curses.COLOR_RED, -1)
    curses.init_pair(6, curses.COLOR_MAGENTA, -1)
    stdscr.keypad(True)

    # Last låneparametrar
    script_dir = os.path.dirname(os.path.abspath(__file__))
    plan_path = os.path.join(script_dir, "nedbetalingsplan.json")
    plan = load_plan(plan_path)
    loan_params = derive_loan_params(plan)
    loan_amount = loan_params["start_balance"]

    # State: felt 0 = månedleg sparing, felt 1 = fondsavkasting (%), felt 2 = skattesats (%)
    active_field = 0
    num_fields = 3
    fields = [DEFAULT_MONTHLY_SAVING, DEFAULT_FUND_RETURN_PCT, DEFAULT_TAX_RATE_PCT]
    cursor_pos = [len(f) for f in fields]

    scroll_offset = 0

    def get_monthly_saving():
        try:
            return int(fields[0]) if fields[0] else 0
        except ValueError:
            return 0

    def get_fund_return():
        try:
            val = float(fields[1]) if fields[1] and fields[1] != "." else 0.0
            return val / 100.0
        except ValueError:
            return 0.0

    def get_tax_rate():
        try:
            val = float(fields[2]) if fields[2] and fields[2] != "." else 0.0
            return val / 100.0
        except ValueError:
            return 0.0

    while True:
        stdscr.erase()
        height, width = stdscr.getmaxyx()

        monthly_saving = get_monthly_saving()
        fund_return = get_fund_return()
        tax_rate = get_tax_rate()

        # Finn breakeven (fond og lån parallelt)
        breakeven = find_breakeven(monthly_saving, fund_return, tax_rate, loan_params)

        row = 1 - scroll_offset
        col_label = 4
        col_value = 32

        # ── TITTEL ──
        title = "FONDSSPARING: NÅR KAN DU BETALE NED LÅNET?"
        bar_str = "─" * max(1, (width - len(title) - 6) // 2)
        header = f"{bar_str}  {title}  {bar_str}"
        safe_addstr(stdscr, row, max(1, (width - len(header)) // 2), header,
                    curses.color_pair(1) | curses.A_BOLD)
        row += 2

        # ── LÅNEINFORMASJON ──
        safe_addstr(stdscr, row, 2, "LÅNEINFORMASJON", curses.color_pair(1) | curses.A_BOLD)
        row += 1
        safe_addstr(stdscr, row, col_label, "Lånebeløp:", curses.color_pair(3))
        safe_addstr(stdscr, row, col_value, f"{format_kr(loan_amount)} kr",
                    curses.color_pair(4) | curses.A_BOLD)
        row += 1
        safe_addstr(stdscr, row, col_label, "Nominell rente:", curses.color_pair(3))
        safe_addstr(stdscr, row, col_value, f"{loan_params['annual_rate']*100:.2f} %")
        row += 1
        safe_addstr(stdscr, row, col_label, "Månedleg betaling:", curses.color_pair(3))
        safe_addstr(stdscr, row, col_value, f"{format_kr(loan_params['monthly_payment'])} kr")
        row += 1
        safe_addstr(stdscr, row, col_label, "Opphavleg løpetid:", curses.color_pair(3))
        safe_addstr(stdscr, row, col_value, months_to_str(loan_params['original_months']))
        row += 2

        # ── INPUT ──
        safe_addstr(stdscr, row, 2, "PARAMETRAR", curses.color_pair(1) | curses.A_BOLD)
        row += 1

        input_start_row = row
        field_labels = ["Månedleg fondssparing:", "Årleg avkasting:", "Skattesats:"]
        field_units = [" kr", " %", " %"]
        field_widths = [14, 8, 8]
        field_x = col_value

        for i, label in enumerate(field_labels):
            marker = "▸" if active_field == i else " "
            attr = curses.A_BOLD if active_field == i else 0
            safe_addstr(stdscr, row, 3, marker, curses.color_pair(4) | curses.A_BOLD)
            safe_addstr(stdscr, row, col_label, label, curses.color_pair(3) | attr)
            safe_addstr(stdscr, row, field_x, "[", curses.color_pair(3))
            fw = field_widths[i]
            padded = fields[i].ljust(fw)
            color = curses.color_pair(4) | curses.A_BOLD if active_field == i else curses.color_pair(3)
            safe_addstr(stdscr, row, field_x + 1, padded[:fw], color)
            safe_addstr(stdscr, row, field_x + fw + 1, "]" + field_units[i], curses.color_pair(3))
            row += 1

        safe_addstr(stdscr, row, col_label,
                    "Tab/piltastar byter felt · PgUp/PgDn scrollar · q avsluttar",
                    curses.color_pair(3))
        row += 2

        # ── RESULTAT ──
        safe_addstr(stdscr, row, 2, "RESULTAT", curses.color_pair(1) | curses.A_BOLD)
        row += 1

        if monthly_saving <= 0:
            safe_addstr(stdscr, row, col_label,
                        "Skriv inn eit sparebeløp for å sjå resultat.",
                        curses.color_pair(4))
            row += 2
        elif breakeven is None:
            safe_addstr(stdscr, row, col_label,
                        "Breakeven vert ikkje nådd innan 1000 år.",
                        curses.color_pair(5) | curses.A_BOLD)
            row += 2
        else:
            safe_addstr(stdscr, row, col_label, "Tid til breakeven:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value, months_to_str(breakeven["months"]),
                        curses.color_pair(2) | curses.A_BOLD)
            row += 2

            safe_addstr(stdscr, row, 3, "Fond ved breakeven:",
                        curses.color_pair(4) | curses.A_BOLD)
            row += 1
            safe_addstr(stdscr, row, col_label, "Totalt investert:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value,
                        f"{format_kr(breakeven['total_invested'])} kr")
            row += 1
            safe_addstr(stdscr, row, col_label, "Fondsverdi (brutto):", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value,
                        f"{format_kr(breakeven['fund_value_gross'])} kr",
                        curses.color_pair(3))
            row += 1
            safe_addstr(stdscr, row, col_label, "Avkasting (før skatt):", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value,
                        f"{format_kr(breakeven['gain'])} kr",
                        curses.color_pair(2))
            row += 1
            safe_addstr(stdscr, row, col_label, "Skatt på avkasting:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value,
                        f"{format_kr(breakeven['tax'])} kr",
                        curses.color_pair(5))
            row += 1
            safe_addstr(stdscr, row, col_label, "Fondsverdi (netto):", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value,
                        f"{format_kr(breakeven['net_value'])} kr",
                        curses.color_pair(2) | curses.A_BOLD)
            row += 2

            safe_addstr(stdscr, row, 3, "Lån ved breakeven:",
                        curses.color_pair(4) | curses.A_BOLD)
            row += 1
            safe_addstr(stdscr, row, col_label, "Restlån:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value,
                        f"{format_kr(breakeven['remaining_loan'])} kr",
                        curses.color_pair(5) | curses.A_BOLD)
            row += 1
            paid_down = loan_amount - breakeven['remaining_loan']
            safe_addstr(stdscr, row, col_label, "Nedbetalt:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value,
                        f"{format_kr(paid_down)} kr ({paid_down/loan_amount*100:.1f} %)",
                        curses.color_pair(2))
            row += 2

            # Overskot: kor mykje ekstra du har etter å ha betalt restlånet
            surplus = breakeven['net_value'] - breakeven['remaining_loan']
            safe_addstr(stdscr, row, col_label, "Overskot etter innfriing:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value,
                        f"{format_kr(surplus)} kr",
                        curses.color_pair(2) | curses.A_BOLD)
            row += 2

            # ── MILEPÅLAR ──
            safe_addstr(stdscr, row, 2, "MILEPÅLAR",
                        curses.color_pair(1) | curses.A_BOLD)
            row += 1

            milestones = [
                (0.25, "25 % av restlånet dekka"),
                (0.50, "50 % av restlånet dekka"),
                (0.75, "75 % av restlånet dekka"),
                (1.00, "100 % – BREAKEVEN"),
            ]
            bar_width = min(30, width - 50)
            for frac, label in milestones:
                m = find_milestone(monthly_saving, fund_return, tax_rate, loan_params, frac)
                if m is not None:
                    time_str = months_to_str(m)
                    progress = min(frac, 1.0)
                    if bar_width > 4:
                        draw_bar(stdscr, row, col_label, bar_width, progress,
                                 "", curses.color_pair(2), curses.color_pair(3))
                        text_x = col_label + bar_width + 2
                    else:
                        text_x = col_label
                    color = curses.color_pair(2) | curses.A_BOLD if frac >= 1.0 else curses.color_pair(3)
                    safe_addstr(stdscr, row, text_x, f"{label}: {time_str}", color)
                else:
                    safe_addstr(stdscr, row, col_label, f"{label}: Vert ikkje nådd",
                                curses.color_pair(5))
                row += 1
            row += 1

            # ── ÅRLEG UTVIKLING ──
            safe_addstr(stdscr, row, 2, "ÅRLEG UTVIKLING (fond vs. restlån)",
                        curses.color_pair(1) | curses.A_BOLD)
            row += 1

            # Overskriftsrad
            safe_addstr(stdscr, row, col_label,
                        f"{'År':<6}{'Fond netto':>14}{'Restlån':>14}{'Differanse':>14}",
                        curses.color_pair(1) | curses.A_BOLD)
            row += 1

            max_year = min((breakeven["months"] // 12) + 1, 50)
            prev_reached = False
            for year in range(1, max_year + 1):
                months_elapsed = year * 12
                snap = simulate_parallel_at_month(
                    monthly_saving, fund_return, tax_rate, loan_params, months_elapsed)

                diff = snap["net_value"] - snap["remaining_loan"]
                reached = diff >= 0

                # Fargekode
                if reached:
                    diff_color = curses.color_pair(2) | curses.A_BOLD
                elif diff > -loan_amount * 0.25:
                    diff_color = curses.color_pair(4)
                else:
                    diff_color = curses.color_pair(5)

                line = f"{year:>4}  {format_kr(snap['net_value']):>14}{format_kr(snap['remaining_loan']):>14}"
                safe_addstr(stdscr, row, col_label, line, curses.color_pair(3))

                diff_str = f"{format_kr(diff):>14}"
                if diff >= 0:
                    diff_str = f"{'+'+ format_kr(diff):>14}"
                safe_addstr(stdscr, row, col_label + len(line), diff_str, diff_color)

                # Marker breakeven-året
                if reached and not prev_reached:
                    marker_x = col_label + len(line) + len(diff_str) + 1
                    safe_addstr(stdscr, row, marker_x, " BREAKEVEN",
                                curses.color_pair(2) | curses.A_BOLD)
                    prev_reached = True

                row += 1

                # Stopp eitt år etter breakeven
                if prev_reached:
                    break

        # ── Lagre total innhaldshøgde for scrolling ──
        total_content_height = row + scroll_offset

        # ── SCROLL-INDIKATOR ──
        if total_content_height > height:
            max_scroll = total_content_height - height + 2
            indicator_parts = []
            if scroll_offset > 0:
                indicator_parts.append("PgUp ↑")
            if scroll_offset < max_scroll:
                indicator_parts.append("↓ PgDn")
            scroll_hint = " │ ".join(indicator_parts)
            pos_info = f" [{scroll_offset+1}/{max_scroll+1}]"
            scroll_text = f"── {scroll_hint}{pos_info} ──"
            safe_addstr(stdscr, height - 1, max(1, (width - len(scroll_text)) // 2),
                        scroll_text, curses.color_pair(4))

        # Plasser cursor i aktivt felt
        cursor_row = input_start_row + active_field
        fw = field_widths[active_field]
        cursor_col = field_x + 1 + cursor_pos[active_field]

        # Auto-scroll
        if total_content_height > height:
            if cursor_row < 1:
                scroll_offset = max(0, scroll_offset + cursor_row - 1)
            elif cursor_row >= height - 2:
                scroll_offset += cursor_row - height + 3

        try:
            stdscr.move(max(0, min(cursor_row, height - 2)), min(cursor_col, width - 1))
        except curses.error:
            pass

        stdscr.refresh()

        # ── Input ──
        ch = stdscr.getch()

        if ch == ord('q') or ch == ord('Q'):
            break
        elif ch == 9 or ch == curses.KEY_DOWN:  # Tab / pil ned
            active_field = (active_field + 1) % num_fields
        elif ch == curses.KEY_UP:
            active_field = (active_field - 1) % num_fields
        elif ch == curses.KEY_BACKSPACE or ch == 127 or ch == 8:
            if cursor_pos[active_field] > 0:
                pos = cursor_pos[active_field]
                fields[active_field] = fields[active_field][:pos-1] + fields[active_field][pos:]
                cursor_pos[active_field] -= 1
                if not fields[active_field]:
                    fields[active_field] = "0"
                    cursor_pos[active_field] = 1
        elif ch == curses.KEY_LEFT:
            if cursor_pos[active_field] > 0:
                cursor_pos[active_field] -= 1
        elif ch == curses.KEY_RIGHT:
            if cursor_pos[active_field] < len(fields[active_field]):
                cursor_pos[active_field] += 1
        elif ch == curses.KEY_DC:
            pos = cursor_pos[active_field]
            if pos < len(fields[active_field]):
                fields[active_field] = fields[active_field][:pos] + fields[active_field][pos+1:]
                if not fields[active_field]:
                    fields[active_field] = "0"
                    cursor_pos[active_field] = 1
        elif 48 <= ch <= 57 or (ch == ord('.') and active_field in (1, 2)):
            max_len = 10 if active_field == 0 else 6
            if len(fields[active_field]) < max_len:
                char = chr(ch)
                pos = cursor_pos[active_field]
                if active_field in (1, 2):
                    # Desimaltal for prosent-felt
                    if char == '.' and '.' in fields[active_field]:
                        pass
                    elif fields[active_field] == "0" and char != '.':
                        if char == "0":
                            pass
                        else:
                            fields[active_field] = char
                            cursor_pos[active_field] = 1
                    else:
                        fields[active_field] = fields[active_field][:pos] + char + fields[active_field][pos:]
                        cursor_pos[active_field] += 1
                else:
                    digit = char
                    if fields[active_field] == "0":
                        if digit == "0":
                            continue
                        fields[active_field] = digit
                        cursor_pos[active_field] = 1
                    else:
                        fields[active_field] = fields[active_field][:pos] + digit + fields[active_field][pos:]
                        cursor_pos[active_field] += 1
        elif ch == curses.KEY_PPAGE:
            scroll_offset = max(0, scroll_offset - 5)
        elif ch == curses.KEY_NPAGE:
            max_scroll = max(0, total_content_height - height + 2)
            scroll_offset = min(max_scroll, scroll_offset + 5)
        elif ch == curses.KEY_RESIZE:
            scroll_offset = 0
            stdscr.clear()


if __name__ == "__main__":
    curses.wrapper(main)
