#!/usr/bin/env python3
"""
Interaktiv TUI-applikasjon for å rekne på ekstra innbetalingar på bustadlån.
Les nedbetalingsplan frå nedbetalingsplan.json og simulerer korleis ekstra
innbetalingar påverkar nedbetalingstid og rentekostnader.

Inkluderer samanlikning med å investere i aksjefond i staden.
"""

import curses
import json
import os

# ── Standardverdi for fondsavkasting og skattesats (brukt som startverdi i TUI) ──
DEFAULT_FUND_RETURN_PCT = "8"  # 8 % forventa årleg avkasting i aksjefond
DEFAULT_TAX_RATE_PCT = "37.84"  # 37.84 % standard skattesats for kapitalinntekter i Noreg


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


def simulate_payoff(balance, annual_rate, monthly_payment, extra_monthly, max_months=1200):
    """
    Simuler nedbetaling og returner (tal_månader, total_rente).
    """
    monthly_rate = annual_rate / 12
    total_interest = 0.0
    months = 0
    b = float(balance)

    while b > 0.50 and months < max_months:
        interest = b * monthly_rate
        total_interest += interest
        principal = monthly_payment - interest + extra_monthly
        if principal <= 0:
            return (float('inf'), float('inf'))
        if b - principal <= 0:
            months += 1
            b = 0
        else:
            b -= principal
            months += 1

    return (months, total_interest)


def simulate_fund(monthly_contribution, num_months, annual_return):
    """
    Simuler månadleg sparing i fond.
    Returner sluttverdien av fondet.
    """
    monthly_return = (1 + annual_return) ** (1 / 12) - 1
    value = 0.0
    for _ in range(int(num_months)):
        value = (value + monthly_contribution) * (1 + monthly_return)
    return value


def apply_tax_to_gain(total_value, total_invested, tax_rate):
    """
    Berekn skatt på avkastinga (ikkje investering).
    Returner (verdi etter skatt, skatt betalt, avkasting før skatt).
    """
    gain = total_value - total_invested
    if gain <= 0:
        return (total_value, 0, gain)
    tax_paid = gain * tax_rate
    value_after_tax = total_value - tax_paid
    return (value_after_tax, tax_paid, gain)


def find_annual_rate(start_balance, monthly_payment, target_interest):
    """
    Finn årleg rente via binærsøk som gjev riktig total rentekostnad.
    """
    low, high = 0.01, 0.15
    for _ in range(200):
        mid = (low + high) / 2
        _, interest = simulate_payoff(start_balance, mid, monthly_payment, 0, 600)
        if interest < target_interest:
            low = mid
        else:
            high = mid
    return (low + high) / 2


def derive_loan_params(plan):
    """Utled låneparametrar frå nedbetalingsplanen."""
    monthly = plan["månedlig"]
    totals = plan["totalt"]

    start_balance = monthly[0]["restgjeld"] + monthly[0]["avdrag"]
    monthly_payment = monthly[0]["aBetale"] - monthly[0]["omkostninger"]
    monthly_cost = monthly[0]["omkostninger"]
    original_total_interest = totals["renter"]

    annual_rate = find_annual_rate(start_balance, monthly_payment, original_total_interest)

    orig_months, orig_interest = simulate_payoff(
        start_balance, annual_rate, monthly_payment, 0
    )

    return {
        "start_balance": start_balance,
        "monthly_payment": monthly_payment,
        "monthly_cost": monthly_cost,
        "annual_rate": annual_rate,
        "original_total_interest": original_total_interest,
        "original_months": orig_months,
    }


def months_to_str(m):
    """Konverter månader til 'X år og Y md' format."""
    if m == float('inf') or m >= 1200:
        return "Aldri nedbetalt"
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

    # Last data
    script_dir = os.path.dirname(os.path.abspath(__file__))
    plan_path = os.path.join(script_dir, "nedbetalingsplan.json")
    plan = load_plan(plan_path)
    params = derive_loan_params(plan)

    # State: felt 0 = månedleg ekstra, felt 1 = årleg ekstra, felt 2 = fondsavkasting (%), felt 3 = skattesats (%)
    active_field = 0
    num_fields = 4
    fields = ["0", "0", DEFAULT_FUND_RETURN_PCT, DEFAULT_TAX_RATE_PCT]
    cursor_pos = [1, 1, 1, 1]

    # Scroll-offset for innhald som ikkje får plass
    scroll_offset = 0

    def get_val(idx):
        try:
            return int(fields[idx]) if fields[idx] else 0
        except ValueError:
            return 0

    def get_fund_return():
        """Hent årleg fondsavkasting frå felt 2 (prosent -> brøk)."""
        try:
            val = float(fields[2]) if fields[2] and fields[2] != "." else 0.0
            return val / 100.0
        except ValueError:
            return 0.0

    def get_tax_rate():
        """Hent skattesats frå felt 3 (prosent -> brøk)."""
        try:
            val = float(fields[3]) if fields[3] and fields[3] != "." else 0.0
            return val / 100.0
        except ValueError:
            return 0.0

    def sync_from_monthly():
        m = get_val(0)
        fields[1] = str(m * 12)
        cursor_pos[1] = len(fields[1])

    def sync_from_yearly():
        y = get_val(1)
        fields[0] = str(y // 12)
        cursor_pos[0] = len(fields[0])

    while True:
        stdscr.erase()
        height, width = stdscr.getmaxyx()

        extra_monthly = get_val(0)

        # Fall tilbake til felt 0 om felt 2 ikkje er synleg
        if active_field == 2 and extra_monthly == 0:
            active_field = 0

        # ── Simuler låneberekningar ──
        orig_months, orig_interest = simulate_payoff(
            params["start_balance"], params["annual_rate"],
            params["monthly_payment"], 0
        )
        new_months, new_interest = simulate_payoff(
            params["start_balance"], params["annual_rate"],
            params["monthly_payment"], extra_monthly
        )

        is_valid = new_months != float('inf')
        saved_interest = orig_interest - new_interest if is_valid else 0
        saved_months = orig_months - new_months if is_valid else 0

        # ── Simuler fondsberekningar ──
        fund_return = get_fund_return()
        tax_rate = get_tax_rate()

        # Alt A: Spar alt i fond over heile opprinnelege løpetida
        fund_a_value = 0.0
        fund_a_gain = 0.0
        fund_a_tax = 0.0
        fund_a_after_tax = 0.0
        # Alt B: Betal ned lånet først, så investér resten i fond
        fund_b_value = 0.0
        fund_b_gain = 0.0
        fund_b_tax = 0.0
        fund_b_after_tax = 0.0

        # Alt C: Nedbetal lånet først, så investér berre original månedleg betaling
        fund_c_value = 0.0
        fund_c_gain = 0.0
        fund_c_tax = 0.0
        fund_c_after_tax = 0.0

        if extra_monthly > 0:
            fund_a_value = simulate_fund(extra_monthly, orig_months, fund_return)
            total_invested_a = extra_monthly * orig_months
            fund_a_after_tax, fund_a_tax, fund_a_gain = apply_tax_to_gain(fund_a_value, total_invested_a, tax_rate)

            # Alt B: Etter lånet er nedbetalt, investér lånebetaling + ekstra
            if is_valid and saved_months > 0:
                remaining_months = orig_months - new_months
                invest_monthly = params["monthly_payment"] + extra_monthly
                fund_b_value = simulate_fund(invest_monthly, remaining_months, fund_return)
                total_invested_b = invest_monthly * remaining_months
                fund_b_after_tax, fund_b_tax, fund_b_gain = apply_tax_to_gain(fund_b_value, total_invested_b, tax_rate)

            # Alt C: Etter lånet er nedbetalt, investér berre original månedleg betaling
            if is_valid and saved_months > 0:
                remaining_months = orig_months - new_months
                invest_monthly = params["monthly_payment"]
                fund_c_value = simulate_fund(invest_monthly, remaining_months, fund_return)
                total_invested_c = invest_monthly * remaining_months
                fund_c_after_tax, fund_c_tax, fund_c_gain = apply_tax_to_gain(fund_c_value, total_invested_c, tax_rate)

        # Nettoresultat med skatt
        net_a = fund_a_after_tax
        net_b = fund_b_after_tax
        net_c = fund_c_after_tax

        row = 1 - scroll_offset
        col_label = 4
        col_value = 28
        fund_input_row = None
        tax_input_row = None

        # ── TITTEL ──
        title = "NEDBETALINGSKALKULATOR"
        bar_str = "─" * ((width - len(title) - 6) // 2)
        header = f"{bar_str}  {title}  {bar_str}"
        safe_addstr(stdscr, row, max(1, (width - len(header)) // 2), header,
                    curses.color_pair(1) | curses.A_BOLD)
        row += 2

        # ── LÅNEINFORMASJON ──
        safe_addstr(stdscr, row, 2, "LÅNEINFORMASJON", curses.color_pair(1) | curses.A_BOLD)
        row += 1
        safe_addstr(stdscr, row, col_label, "Lånebeløp:", curses.color_pair(3))
        safe_addstr(stdscr, row, col_value, f"{format_kr(params['start_balance'])} kr")
        row += 1
        safe_addstr(stdscr, row, col_label, "Nominell rente:", curses.color_pair(3))
        safe_addstr(stdscr, row, col_value, f"{params['annual_rate']*100:.2f} %")
        row += 1
        safe_addstr(stdscr, row, col_label, "Månedleg betaling:", curses.color_pair(3))
        safe_addstr(stdscr, row, col_value,
                    f"{format_kr(params['monthly_payment'])} kr (+ {format_kr(params['monthly_cost'])} kr omkostn.)")
        row += 2

        # ── EKSTRA INNBETALING ──
        safe_addstr(stdscr, row, 2, "EKSTRA INNBETALING", curses.color_pair(1) | curses.A_BOLD)
        row += 1

        input_start_row = row
        field_labels = ["Månedleg ekstra:", "Årleg ekstra:"]
        field_x = col_value
        field_width = 14

        for i, label in enumerate(field_labels):
            marker = "▸" if active_field == i else " "
            attr = curses.A_BOLD if active_field == i else 0
            safe_addstr(stdscr, row, 3, marker, curses.color_pair(4) | curses.A_BOLD)
            safe_addstr(stdscr, row, col_label, label, curses.color_pair(3) | attr)
            safe_addstr(stdscr, row, field_x, "[", curses.color_pair(3))
            padded = fields[i].ljust(field_width)
            color = curses.color_pair(4) | curses.A_BOLD if active_field == i else curses.color_pair(3)
            safe_addstr(stdscr, row, field_x + 1, padded[:field_width], color)
            safe_addstr(stdscr, row, field_x + field_width + 1, "] kr", curses.color_pair(3))
            row += 1

        safe_addstr(stdscr, row, col_label, "Tab/piltastar byter felt · PgUp/PgDn scrollar · q avsluttar",
                   curses.color_pair(3))
        row += 2

        # ── RESULTAT ──
        safe_addstr(stdscr, row, 2, "RESULTAT", curses.color_pair(1) | curses.A_BOLD)
        row += 1
        safe_addstr(stdscr, row, col_label, "Opprinneleg tid:", curses.color_pair(3))
        safe_addstr(stdscr, row, col_value, months_to_str(orig_months))
        row += 1
        safe_addstr(stdscr, row, col_label, "Ny tid:", curses.color_pair(3))
        if is_valid:
            safe_addstr(stdscr, row, col_value, months_to_str(new_months),
                        curses.color_pair(2) | curses.A_BOLD)
        else:
            safe_addstr(stdscr, row, col_value, "Aldri nedbetalt", curses.color_pair(5))
        row += 1
        if is_valid and saved_months > 0:
            safe_addstr(stdscr, row, col_label, "Spart tid:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value, months_to_str(saved_months),
                        curses.color_pair(6) | curses.A_BOLD)
        row += 2

        safe_addstr(stdscr, row, col_label, "Opprinneleg rente:", curses.color_pair(3))
        safe_addstr(stdscr, row, col_value, f"{format_kr(orig_interest)} kr")
        row += 1
        safe_addstr(stdscr, row, col_label, "Ny total rente:", curses.color_pair(3))
        if is_valid:
            safe_addstr(stdscr, row, col_value, f"{format_kr(new_interest)} kr",
                        curses.color_pair(2) | curses.A_BOLD)
        else:
            safe_addstr(stdscr, row, col_value, "—", curses.color_pair(5))
        row += 1
        if is_valid and saved_interest > 0:
            safe_addstr(stdscr, row, col_label, "Spart rente:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value, f"{format_kr(saved_interest)} kr",
                        curses.color_pair(6) | curses.A_BOLD)
        row += 2

        # ── TIDSLINJE ──
        if orig_months != float('inf'):
            safe_addstr(stdscr, row, 2, "TIDSLINJE", curses.color_pair(1) | curses.A_BOLD)
            row += 1
            bar_width = min(45, width - 35)
            if bar_width > 8:
                safe_addstr(stdscr, row, col_label, "Opprinneleg:", curses.color_pair(3))
                draw_bar(stdscr, row, 18, bar_width, 1.0, months_to_str(orig_months),
                         curses.color_pair(5), curses.color_pair(3))
                row += 1
                if is_valid:
                    frac = new_months / orig_months if orig_months > 0 else 1
                    safe_addstr(stdscr, row, col_label, "Ny:", curses.color_pair(3))
                    draw_bar(stdscr, row, 18, bar_width, frac, months_to_str(new_months),
                             curses.color_pair(2), curses.color_pair(3))
                row += 2

        # ── AKSJEFOND-SAMANLIKNING ──
        if extra_monthly > 0 and is_valid:
            safe_addstr(stdscr, row, 2, "AKSJEFOND-SAMANLIKNING",
                        curses.color_pair(1) | curses.A_BOLD)
            row += 1

            # Redigerbart felt for fondsavkasting
            fund_field_idx = 2
            marker = "▸" if active_field == fund_field_idx else " "
            attr = curses.A_BOLD if active_field == fund_field_idx else 0
            safe_addstr(stdscr, row, 3, marker, curses.color_pair(4) | curses.A_BOLD)
            safe_addstr(stdscr, row, col_label, "Årleg avkasting:", curses.color_pair(3) | attr)
            safe_addstr(stdscr, row, field_x, "[", curses.color_pair(3))
            fund_field_width = 8
            padded_fund = fields[fund_field_idx].ljust(fund_field_width)
            color = curses.color_pair(4) | curses.A_BOLD if active_field == fund_field_idx else curses.color_pair(3)
            safe_addstr(stdscr, row, field_x + 1, padded_fund[:fund_field_width], color)
            safe_addstr(stdscr, row, field_x + fund_field_width + 1, "] %", curses.color_pair(3))
            fund_input_row = row
            row += 1

            # Redigerbart felt for skattesats
            tax_field_idx = 3
            marker = "▸" if active_field == tax_field_idx else " "
            attr = curses.A_BOLD if active_field == tax_field_idx else 0
            safe_addstr(stdscr, row, 3, marker, curses.color_pair(4) | curses.A_BOLD)
            safe_addstr(stdscr, row, col_label, "Skattesats:", curses.color_pair(3) | attr)
            safe_addstr(stdscr, row, field_x, "[", curses.color_pair(3))
            tax_field_width = 8
            padded_tax = fields[tax_field_idx].ljust(tax_field_width)
            color = curses.color_pair(4) | curses.A_BOLD if active_field == tax_field_idx else curses.color_pair(3)
            safe_addstr(stdscr, row, field_x + 1, padded_tax[:tax_field_width], color)
            safe_addstr(stdscr, row, field_x + tax_field_width + 1, "] %", curses.color_pair(3))
            tax_input_row = row
            row += 2

            # Alt A
            safe_addstr(stdscr, row, 3, "Alt A: Spar i fond i staden for ekstra nedbetaling",
                        curses.color_pair(4) | curses.A_BOLD)
            row += 1
            safe_addstr(stdscr, row, col_label, "Strategi:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value,
                        f"Spar {format_kr(extra_monthly)} kr/md i fond i {months_to_str(orig_months)}")
            row += 1
            safe_addstr(stdscr, row, col_label, "Fondsverdi (brutto):", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value, f"{format_kr(fund_a_value)} kr",
                        curses.color_pair(3))
            row += 1
            total_invested_a = extra_monthly * orig_months
            safe_addstr(stdscr, row, col_label, "Investert:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value, f"{format_kr(total_invested_a)} kr")
            row += 1
            safe_addstr(stdscr, row, col_label, "Avkasting (før skatt):", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value, f"{format_kr(fund_a_gain)} kr",
                        curses.color_pair(2))
            row += 1
            safe_addstr(stdscr, row, col_label, "Skatt på avkasting:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value, f"{format_kr(fund_a_tax)} kr",
                        curses.color_pair(5))
            row += 1
            safe_addstr(stdscr, row, col_label, "Fondsverdi (netto):", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value, f"{format_kr(fund_a_after_tax)} kr",
                        curses.color_pair(2) | curses.A_BOLD)
            row += 1
            annual_yield_a = fund_a_value * fund_return
            safe_addstr(stdscr, row, col_label, "Årleg avkasting:", curses.color_pair(3))
            safe_addstr(stdscr, row, col_value, f"{format_kr(annual_yield_a)} kr/år (av brutto)",
                        curses.color_pair(4))
            row += 2

            # Alt B
            safe_addstr(stdscr, row, 3, "Alt B: Nedbetal lånet først, så spar i fond",
                        curses.color_pair(4) | curses.A_BOLD)
            row += 1
            if saved_months > 0:
                remaining_months = orig_months - new_months
                invest_monthly = params["monthly_payment"] + extra_monthly
                safe_addstr(stdscr, row, col_label, "Strategi:", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value,
                            f"Nedbetal på {months_to_str(new_months)}, "
                            f"så spar {format_kr(invest_monthly)} kr/md i {months_to_str(remaining_months)}")
                row += 1
                safe_addstr(stdscr, row, col_label, "Fondsverdi (brutto):", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(fund_b_value)} kr",
                            curses.color_pair(3))
                row += 1
                total_invested_b = invest_monthly * remaining_months
                safe_addstr(stdscr, row, col_label, "Investert:", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(total_invested_b)} kr")
                row += 1
                safe_addstr(stdscr, row, col_label, "Avkasting (før skatt):", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(fund_b_gain)} kr",
                            curses.color_pair(2))
                row += 1
                safe_addstr(stdscr, row, col_label, "Skatt på avkasting:", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(fund_b_tax)} kr",
                            curses.color_pair(5))
                row += 1
                safe_addstr(stdscr, row, col_label, "Fondsverdi (netto):", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(net_b)} kr",
                            curses.color_pair(2) | curses.A_BOLD)
                row += 1
                annual_yield_b = fund_b_value * fund_return
                safe_addstr(stdscr, row, col_label, "Årleg avkasting:", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(annual_yield_b)} kr/år (av brutto)",
                            curses.color_pair(4))
            else:
                safe_addstr(stdscr, row, col_label, "(Ingen ekstra tid att til investering)",
                            curses.color_pair(3))
            row += 2

            # Alt C
            safe_addstr(stdscr, row, 3, "Alt C: Nedbetal lånet først, så spar berre vanleg betaling i fond",
                        curses.color_pair(4) | curses.A_BOLD)
            row += 1
            if saved_months > 0:
                remaining_months = orig_months - new_months
                invest_monthly_c = params["monthly_payment"]
                safe_addstr(stdscr, row, col_label, "Strategi:", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value,
                            f"Nedbetal på {months_to_str(new_months)}, "
                            f"så spar {format_kr(invest_monthly_c)} kr/md i {months_to_str(remaining_months)}")
                row += 1
                safe_addstr(stdscr, row, col_label, "Fondsverdi (brutto):", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(fund_c_value)} kr",
                            curses.color_pair(3))
                row += 1
                total_invested_c = invest_monthly_c * remaining_months
                safe_addstr(stdscr, row, col_label, "Investert:", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(total_invested_c)} kr")
                row += 1
                safe_addstr(stdscr, row, col_label, "Avkasting (før skatt):", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(fund_c_gain)} kr",
                            curses.color_pair(2))
                row += 1
                safe_addstr(stdscr, row, col_label, "Skatt på avkasting:", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(fund_c_tax)} kr",
                            curses.color_pair(5))
                row += 1
                safe_addstr(stdscr, row, col_label, "Fondsverdi (netto):", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(net_c)} kr",
                            curses.color_pair(2) | curses.A_BOLD)
                row += 1
                annual_yield_c = fund_c_value * fund_return
                safe_addstr(stdscr, row, col_label, "Årleg avkasting:", curses.color_pair(3))
                safe_addstr(stdscr, row, col_value, f"{format_kr(annual_yield_c)} kr/år (av brutto)",
                            curses.color_pair(4))
            else:
                safe_addstr(stdscr, row, col_label, "(Ingen ekstra tid att til investering)",
                            curses.color_pair(3))
            row += 2

            # ── KONKLUSJON ──
            safe_addstr(stdscr, row, 2, "KONKLUSJON", curses.color_pair(1) | curses.A_BOLD)
            row += 1
            results = [("A", net_a), ("B", net_b), ("C", net_c)]
            results.sort(key=lambda x: x[1], reverse=True)
            best_label, best_val = results[0]
            second_label, second_val = results[1]
            third_label, third_val = results[2]

            alt_names = {
                "A": "fond",
                "B": "nedbetal+fond+ekstra",
                "C": "nedbetal+fond",
            }

            if best_val > second_val:
                safe_addstr(stdscr, row, col_label,
                            f"Alt {best_label} ({alt_names[best_label]}) er best med {format_kr(best_val)} kr netto",
                            curses.color_pair(2) | curses.A_BOLD)
                row += 1
                diff_2 = best_val - second_val
                diff_3 = best_val - third_val
                safe_addstr(stdscr, row, col_label,
                            f"  +{format_kr(diff_2)} kr meir enn Alt {second_label} ({alt_names[second_label]})",
                            curses.color_pair(3))
                row += 1
                safe_addstr(stdscr, row, col_label,
                            f"  +{format_kr(diff_3)} kr meir enn Alt {third_label} ({alt_names[third_label]})",
                            curses.color_pair(3))
            else:
                safe_addstr(stdscr, row, col_label,
                            "Alternativa gjev likt resultat",
                            curses.color_pair(3))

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
        if active_field <= 1:
            cursor_row = input_start_row + active_field
        elif active_field == 2:
            cursor_row = fund_input_row if fund_input_row is not None else input_start_row
        else:  # active_field == 3 (skattesats)
            cursor_row = tax_input_row if tax_input_row is not None else input_start_row
        cursor_col = field_x + 1 + cursor_pos[active_field]

        # Auto-scroll slik at aktivt felt alltid er synleg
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
        elif ch == 9 or ch == curses.KEY_DOWN:
            active_field = (active_field + 1) % num_fields
            # Hopp over felt 2 og 3 dersom aksjefond-seksjonen ikkje er synleg
            if active_field in (2, 3) and fund_input_row is None:
                active_field = 0
        elif ch == curses.KEY_UP:
            active_field = (active_field - 1) % num_fields
            # Hopp over felt 2 og 3 dersom aksjefond-seksjonen ikkje er synleg
            if active_field in (2, 3) and fund_input_row is None:
                active_field = 1
        elif ch == curses.KEY_BACKSPACE or ch == 127 or ch == 8:
            if cursor_pos[active_field] > 0:
                pos = cursor_pos[active_field]
                fields[active_field] = fields[active_field][:pos-1] + fields[active_field][pos:]
                cursor_pos[active_field] -= 1
                if not fields[active_field]:
                    fields[active_field] = "0"
                    cursor_pos[active_field] = 1
                if active_field == 0:
                    sync_from_monthly()
                elif active_field == 1:
                    sync_from_yearly()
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
                if active_field == 0:
                    sync_from_monthly()
                elif active_field == 1:
                    sync_from_yearly()
        elif 48 <= ch <= 57 or (ch == ord('.') and active_field in (2, 3)):
            max_len = 10 if active_field <= 1 else 6
            if len(fields[active_field]) < max_len:
                char = chr(ch)
                pos = cursor_pos[active_field]
                # For felt 2 og 3 (fondsavkasting og skattesats): tillat desimaltal
                if active_field in (2, 3):
                    # Berre eitt desimalpunkt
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
                    if active_field == 0:
                        sync_from_monthly()
                    elif active_field == 1:
                        sync_from_yearly()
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
