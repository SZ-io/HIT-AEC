"""Checks that simple rules can't catch almost all the attacks. DATA_CHECK.md has the results.

From src/aec: python -m generator.data_check
It reads the saved dataset, prints the results and writes nothing.
"""

from collections import defaultdict

from generator.attacks import ATTACK_COUNTS, given_up_details
from generator.clue_search import CLUE_AUC, all_fields, meaningless_fields, search_clues
from generator.dataset import COMMAND, PARTS, load_part
from generator.generate import create_history, final_states
from generator.surprises import SURPRISE_PERCENT
from generator.travel import can_travel

# Fixed before looking at the results. Don't tune these.
MANY_FAILED_ATTEMPTS = 4
RULES_AT_ONCE = 2
TOO_EASY_CAUGHT = 80  # percent of all attacks
TOO_EASY_FALSE_ALARMS = 5  # percent of all harmless logins
GIVEN_UP_LIMIT = 1  # percent of all attacks

SIMPLE_RULES = ["1. New IP", "2. New device", "3. New provider", "4. Failed attempts", "5. Impossible travel"]
COMBINED_RULE = "6. At least two"
RULES = SIMPLE_RULES + [COMBINED_RULE]
CHECKED_PARTS = ["validation", "test"]


def check_rules(login, earlier):
    """Return {rule: True or False}. The earlier logins are of the same user, in time order."""
    previous = earlier[-1] if earlier else None
    answers = [
        login.ip_address not in {e.ip_address for e in earlier},
        (login.device, login.browser) not in {(e.device, e.browser) for e in earlier},
        login.isp not in {e.isp for e in earlier},
        login.failed_attempts >= MANY_FAILED_ATTEMPTS,
        previous is not None and not can_travel(previous.city, previous.timestamp, login.city, login.timestamp),
    ]
    alarms = dict(zip(SIMPLE_RULES, answers))
    alarms[COMBINED_RULE] = sum(answers) >= RULES_AT_ONCE
    return alarms


def check_history(logins):
    """Return {login_id: alarms} for logins in time order.

    Each login is compared with all earlier logins of its user. Attacks are not removed from them,
    because a live system doesn't know which logins were attacks.
    """
    earlier = defaultdict(list)
    alarms = {}
    for login in logins:
        alarms[login.login_id] = check_rules(login, earlier[login.user_id])
        earlier[login.user_id].append(login)
    return alarms


def group_logins(pairs):
    """Return {group name: login IDs}, for all attacks, all harmless logins and each kind of them."""
    groups = {"All attacks": [], **{name: [] for name in ATTACK_COUNTS}}
    groups |= {"All harmless": [], "normal": [], **{name: [] for name in SURPRISE_PERCENT}}
    for login, label in pairs:
        groups["All attacks" if label.is_attack else "All harmless"].append(login.login_id)
        # The regular trips of user 06 are normal logins, as in info.json.
        groups["normal" if label.scenario == "regular_trip" else label.scenario].append(login.login_id)
    return groups


def alarm_percent(rule, login_ids, alarms):
    return 100 * sum(alarms[login_id][rule] for login_id in login_ids) / len(login_ids)


def is_too_easy(caught, false_alarms):
    return caught > TOO_EASY_CAUGHT and false_alarms <= TOO_EASY_FALSE_ALARMS


def print_table(headers, rows):
    """Print a Markdown table."""
    for row in [headers, ["---"] * len(headers), *rows]:
        print("| " + " | ".join(str(cell) for cell in row) + " |")
    print()


def report_rules(part, pairs, alarms):
    """Print the tables of one part. Return {rule: (percent caught, percent false alarms)}."""
    groups = group_logins(pairs)
    names = list(groups)
    split = names.index("All harmless")
    for title, columns in [("attacks caught", names[:split]), ("false alarms", names[split:])]:
        print(f"### {part}: {title} (%)\n")
        rows = [[rule] + [f"{alarm_percent(rule, groups[name], alarms):.1f}" for name in columns] for rule in RULES]
        print_table(["Rule"] + [f"{name} ({len(groups[name])})" for name in columns], rows)
    return {
        rule: tuple(alarm_percent(rule, groups[name], alarms) for name in ("All attacks", "All harmless"))
        for rule in RULES
    }


def report_clues(parts):
    """Print what the two decision trees found. Return the accidental clues, as a list of sentences."""
    clues = []
    for title, make_fields in [("all raw fields", all_fields), ("only the meaningless fields", meaningless_fields)]:
        auc, used = search_clues(parts["validation"], parts["test"], make_fields)
        print(f"### Decision tree: {title}\n\nROC AUC on test: {auc:.3f}\n")
        rows = sorted(used.items(), key=lambda item: -item[1][0])
        print_table(
            ["Field", "Share of the tree (%)", "AUC lost on test without it"],
            [[name, f"{100 * share:.1f}", f"{lost:.3f}"] for name, (share, lost) in rows],
        )
        if make_fields is meaningless_fields and auc > CLUE_AUC:
            clues.append(f"the meaningless fields give attacks away (ROC AUC {auc:.3f}, the limit is {CLUE_AUC:.2f})")
    return clues


def count_given_up(pairs, states):
    """Return {attack type: (attacks, with a given-up IP, with a given-up device, with any of them)}.

    The pairs are the whole history, because the later logins show what a user still has.
    """
    own = defaultdict(list)
    for login, label in pairs:
        if not label.is_attack:
            own[login.user_id].append(login)
    found = {attack_type: [] for attack_type in ATTACK_COUNTS}
    for login, label in pairs:
        if label.is_attack:
            found[label.attack_type].append(given_up_details(login, own[login.user_id], states[login.user_id]))
    found["All attacks"] = [details for group in found.values() for details in group]
    return {
        name: (
            len(group),
            sum("ip" in details for details in group),
            sum("device_and_browser" in details for details in group),
            sum(bool(details) for details in group),
        )
        for name, group in found.items()
    }


def report_given_up(pairs, states):
    """Print how many attacks use something the user has given up. Return the accidental clues, like report_clues."""
    counts = count_given_up(pairs, states)
    print("### Attacks that use an IP or a device the user has given up (all three parts)\n")
    headers = ["Attack type", "Attacks", "Given-up IP", "Given-up device", "Any of them", "Any of them (%)"]
    rows = [[name, *numbers, f"{100 * numbers[-1] / numbers[0]:.1f}"] for name, numbers in counts.items()]
    print_table(headers, rows)
    total, _, _, given_up = counts["All attacks"]
    percent = 100 * given_up / total
    if percent > GIVEN_UP_LIMIT:
        return [f"{percent:.1f}% of the attacks use an IP or a device the user has given up"]
    return []


def conclusion(results, clues):
    """Return the last line: is the data too easy, and why.

    results is {(rule, part): (percent caught, percent false alarms)}, and clues is a list of sentences.
    """
    limits = f"the limit is more than {TOO_EASY_CAUGHT}% with {TOO_EASY_FALSE_ALARMS}% or less"
    reasons = [
        f'rule "{rule}" catches {caught:.1f}% of the attacks in {part} with {false_alarms:.1f}% false alarms ({limits})'
        for (rule, part), (caught, false_alarms) in results.items()
        if is_too_easy(caught, false_alarms)
    ]
    if reasons + clues:
        return "RESULT: the data is TOO EASY, because " + ", and ".join(reasons + clues) + "."
    (rule, part), (caught, false_alarms) = max(results.items(), key=lambda item: item[1][0])
    return (
        f'RESULT: the data is NOT too easy. The best rule, "{rule}", catches only {caught:.1f}% of the attacks '
        f"in {part} with {false_alarms:.1f}% false alarms ({limits}), and no accidental clue was found."
    )


def main():
    try:
        parts = {part: load_part(part, with_labels=True) for part in PARTS}
    except FileNotFoundError as error:
        raise SystemExit(str(error))  # only the message, without the long Python error
    # The files don't say what the users have at the end, so the same history is created again in memory.
    history, networks, normal_history = create_history(seed=42, weeks=24)
    if [pair for part in PARTS for pair in parts[part]] != history:
        raise SystemExit(f"The dataset on your computer is from another version. Create it again:\n{COMMAND}")
    alarms = check_history([login for part in PARTS for login, _ in parts[part]])
    results = {}
    for part in CHECKED_PARTS:
        for rule, percents in report_rules(part, parts[part], alarms).items():
            results[rule, part] = percents
    clues = report_given_up(history, final_states(networks, normal_history, history)) + report_clues(parts)
    print(conclusion(results, clues))


if __name__ == "__main__":
    main()
