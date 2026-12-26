"""The habits of all 15 users. This is the only file to edit when adjusting them.

All shares and chances are percentages.

- places: share of logins from home, from work and on the phone network.
- devices: for each place, how often each (device, browser) pair is used there.
  Laptops and desktops are only rarely used on the phone network.
- providers: the usual internet provider in each place.
- usual_hour, hour_spread: 8.5 and 1.0 mean "around 08:30, give or take an hour".
- usual_days: the days on which the user's activity or shift STARTS. See "Shifts after midnight".
- logins_per_day: average number of logins on a usual day.
- mistype_percent: chance of at least one wrong password before a login.
- new_ip_percent: chance that a login comes from an IP address the user never used before.
  It applies only to logins in Israel.
- trips: trips abroad, or None. See "Trips abroad".

Shifts after midnight (for issue #6)
    A usual day is the day the shift starts, not always the date of the login.
    user_04 starts on Wednesday at about 23:30, so a login on Thursday at 00:30 belongs to
    Wednesday's shift and is normal, even though Thursday is not one of the usual days.
    To get this right, first pick a usual day, then add the hours to that day's midnight.
    Hour 24.5 means 00:30 on the next date, so never wrap the hour back to 0-23 on the same date.

Trips abroad (for issue #6)
    Each trip is to one of the cities, chosen with equal chance, and lasts min_days to max_days.
    All logins during the trip come from that city. They use a provider of that country and one
    hotel IP address, which stays the same for the whole trip. new_ip_percent is not used abroad.
"""

# How many known IP addresses each user has in each place. Phone networks change addresses often.
KNOWN_IP_COUNTS = {"home": 1, "work": 2, "phone_network": 4}

HABITS = {
    "user_01": {
        "description": "Office worker",
        "home_city": "Tel Aviv",
        "work_city": "Ramat Gan",
        "places": {"home": 20, "work": 70, "phone_network": 10},
        "devices": {
            "home": {("MacBook", "Safari"): 70, ("MacBook", "Chrome"): 20, ("iPhone", "Safari"): 10},
            "work": {("MacBook", "Safari"): 73, ("MacBook", "Chrome"): 25, ("iPhone", "Safari"): 2},
            "phone_network": {("iPhone", "Safari"): 95, ("MacBook", "Safari"): 5},
        },
        "providers": {"home": "Bezeq", "work": "Partner", "phone_network": "Cellcom"},
        "usual_hour": 9.0,
        "hour_spread": 1.0,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu"],
        "logins_per_day": 3,
        "mistype_percent": 5,
        "new_ip_percent": 4,
        "trips": None,
    },
    "user_02": {
        "description": "Accountant, very regular",
        "home_city": "Holon",
        "work_city": "Tel Aviv",
        "places": {"home": 5, "work": 90, "phone_network": 5},
        "devices": {
            "home": {("Windows", "Chrome"): 80, ("Android", "Chrome"): 20},
            "work": {("Windows", "Chrome"): 98, ("Android", "Chrome"): 2},
            "phone_network": {("Android", "Chrome"): 98, ("Windows", "Chrome"): 2},
        },
        "providers": {"home": "HOT", "work": "Bezeq", "phone_network": "Pelephone"},
        "usual_hour": 8.0,
        "hour_spread": 0.5,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu"],
        "logins_per_day": 2,
        "mistype_percent": 3,
        "new_ip_percent": 2,
        "trips": None,
    },
    "user_03": {
        "description": "Office manager, long commute",
        "home_city": "Jerusalem",
        "work_city": "Tel Aviv",
        "places": {"home": 15, "work": 65, "phone_network": 20},
        "devices": {
            "home": {("Windows", "Edge"): 80, ("iPhone", "Safari"): 20},
            "work": {("Windows", "Edge"): 95, ("iPhone", "Safari"): 5},
            "phone_network": {("iPhone", "Safari"): 95, ("Windows", "Edge"): 5},
        },
        "providers": {"home": "Bezeq", "work": "Bezeq", "phone_network": "Partner"},
        "usual_hour": 8.5,
        "hour_spread": 1.0,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu"],
        "logins_per_day": 3,
        "mistype_percent": 12,
        "new_ip_percent": 5,
        "trips": None,
    },
    "user_04": {
        "description": "Night-shift nurse",
        "home_city": "Haifa",
        "work_city": "Haifa",
        "places": {"home": 15, "work": 70, "phone_network": 15},
        "devices": {
            "home": {("Windows", "Chrome"): 70, ("Android", "Chrome"): 30},
            "work": {("Windows", "Chrome"): 95, ("Android", "Chrome"): 5},
            "phone_network": {("Android", "Chrome"): 98, ("Windows", "Chrome"): 2},
        },
        "providers": {"home": "HOT", "work": "Bezeq", "phone_network": "Cellcom"},
        "usual_hour": 23.5,
        "hour_spread": 1.5,
        "usual_days": ["Sat", "Sun", "Mon", "Tue", "Wed"],
        "logins_per_day": 2,
        "mistype_percent": 10,
        "new_ip_percent": 5,
        "trips": None,
    },
    "user_05": {
        "description": "Weekend hotel receptionist",
        "home_city": "Be'er Sheva",
        "work_city": "Ashdod",
        "places": {"home": 10, "work": 75, "phone_network": 15},
        "devices": {
            "home": {("Windows", "Edge"): 65, ("Android", "Chrome"): 35},
            "work": {("Windows", "Edge"): 96, ("Android", "Chrome"): 4},
            "phone_network": {("Android", "Chrome"): 98, ("Windows", "Edge"): 2},
        },
        "providers": {"home": "Partner", "work": "HOT", "phone_network": "Pelephone"},
        "usual_hour": 14.0,
        "hour_spread": 2.0,
        "usual_days": ["Thu", "Fri", "Sat"],
        "logins_per_day": 2,
        "mistype_percent": 8,
        "new_ip_percent": 6,
        "trips": None,
    },
    "user_06": {
        "description": "Sales manager, travels often",
        "home_city": "Herzliya",
        "work_city": "Tel Aviv",
        "places": {"home": 25, "work": 40, "phone_network": 35},
        "devices": {
            "home": {("MacBook", "Chrome"): 80, ("iPhone", "Safari"): 20},
            "work": {("MacBook", "Chrome"): 90, ("iPhone", "Safari"): 10},
            "phone_network": {("iPhone", "Safari"): 90, ("MacBook", "Chrome"): 10},
        },
        "providers": {"home": "HOT", "work": "Bezeq", "phone_network": "Partner"},
        "usual_hour": 10.0,
        "hour_spread": 3.0,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri"],
        "logins_per_day": 4,
        "mistype_percent": 6,
        "new_ip_percent": 30,
        # About a quarter of the days are abroad: 2 trips of 3-5 days in a 30-day month.
        "trips": {"cities": ["London", "Berlin", "New York"], "trips_per_month": 2, "min_days": 3, "max_days": 5},
    },
    "user_07": {
        "description": "Developer with four devices",
        "home_city": "Ramat Gan",
        "work_city": "Herzliya",
        "places": {"home": 40, "work": 45, "phone_network": 15},
        "devices": {
            "home": {("Windows", "Firefox"): 40, ("MacBook", "Chrome"): 30, ("iPad", "Safari"): 25, ("Android", "Chrome"): 5},
            "work": {("MacBook", "Chrome"): 65, ("Windows", "Firefox"): 30, ("iPad", "Safari"): 3, ("Android", "Chrome"): 2},
            "phone_network": {("Android", "Chrome"): 85, ("iPad", "Safari"): 10, ("MacBook", "Chrome"): 5},
        },
        "providers": {"home": "Partner", "work": "Cellcom", "phone_network": "Cellcom"},
        "usual_hour": 11.0,
        "hour_spread": 3.0,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu"],
        "logins_per_day": 5,
        "mistype_percent": 2,
        "new_ip_percent": 10,
        "trips": None,
    },
    "user_08": {
        "description": "Designer, home and cafes",
        "home_city": "Kfar Saba",
        "work_city": "Petah Tikva",
        "places": {"home": 75, "work": 10, "phone_network": 15},
        "devices": {
            "home": {("MacBook", "Safari"): 60, ("MacBook", "Chrome"): 32, ("iPhone", "Safari"): 8},
            "work": {("MacBook", "Safari"): 70, ("MacBook", "Chrome"): 25, ("iPhone", "Safari"): 5},
            "phone_network": {("iPhone", "Safari"): 90, ("MacBook", "Safari"): 10},
        },
        "providers": {"home": "Bezeq", "work": "HOT", "phone_network": "Partner"},
        "usual_hour": 10.0,
        "hour_spread": 2.0,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu"],
        "logins_per_day": 3,
        "mistype_percent": 4,
        "new_ip_percent": 25,
        "trips": None,
    },
    "user_09": {
        "description": "Student, evenings",
        "home_city": "Ashdod",
        "work_city": "Be'er Sheva",
        "places": {"home": 45, "work": 35, "phone_network": 20},
        "devices": {
            "home": {("Windows", "Chrome"): 80, ("Android", "Chrome"): 20},
            "work": {("Windows", "Chrome"): 85, ("Android", "Chrome"): 15},
            "phone_network": {("Android", "Chrome"): 95, ("Windows", "Chrome"): 5},
        },
        "providers": {"home": "HOT", "work": "Partner", "phone_network": "Golan Telecom"},
        "usual_hour": 19.0,
        "hour_spread": 3.0,
        "usual_days": ["Sat", "Sun", "Mon", "Tue", "Wed", "Thu"],
        "logins_per_day": 2,
        "mistype_percent": 9,
        "new_ip_percent": 15,
        "trips": None,
    },
    "user_10": {
        "description": "Warehouse manager, early bird",
        "home_city": "Ashdod",
        "work_city": "Holon",
        "places": {"home": 10, "work": 80, "phone_network": 10},
        "devices": {
            "home": {("Windows", "Edge"): 75, ("Android", "Chrome"): 25},
            "work": {("Windows", "Edge"): 95, ("Android", "Chrome"): 5},
            "phone_network": {("Android", "Chrome"): 98, ("Windows", "Edge"): 2},
        },
        "providers": {"home": "Bezeq", "work": "Cellcom", "phone_network": "Pelephone"},
        "usual_hour": 5.5,
        "hour_spread": 0.5,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri"],
        "logins_per_day": 2,
        "mistype_percent": 6,
        "new_ip_percent": 3,
        "trips": None,
    },
    "user_11": {
        "description": "Retired volunteer",
        "home_city": "Netanya",
        "work_city": "Netanya",
        "places": {"home": 85, "work": 10, "phone_network": 5},
        "devices": {
            "home": {("iPad", "Safari"): 80, ("Windows", "Chrome"): 20},
            "work": {("Windows", "Chrome"): 70, ("iPad", "Safari"): 30},
            "phone_network": {("iPad", "Safari"): 100},
        },
        "providers": {"home": "Bezeq", "work": "HOT", "phone_network": "Cellcom"},
        "usual_hour": 16.0,
        "hour_spread": 2.0,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"],
        "logins_per_day": 1,
        "mistype_percent": 25,
        "new_ip_percent": 1,
        "trips": None,
    },
    "user_12": {
        "description": "Teacher, afternoons",
        "home_city": "Jerusalem",
        "work_city": "Jerusalem",
        "places": {"home": 55, "work": 40, "phone_network": 5},
        "devices": {
            "home": {("Windows", "Chrome"): 95, ("iPhone", "Chrome"): 5},
            "work": {("Windows", "Chrome"): 97, ("iPhone", "Chrome"): 3},
            "phone_network": {("iPhone", "Chrome"): 98, ("Windows", "Chrome"): 2},
        },
        "providers": {"home": "HOT", "work": "Bezeq", "phone_network": "Pelephone"},
        "usual_hour": 14.5,
        "hour_spread": 1.5,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri"],
        "logins_per_day": 2,
        "mistype_percent": 7,
        "new_ip_percent": 4,
        "trips": None,
    },
    "user_13": {
        "description": "Support agent, evening shift",
        "home_city": "Petah Tikva",
        "work_city": "Holon",
        "places": {"home": 10, "work": 85, "phone_network": 5},
        "devices": {
            "home": {("Windows", "Firefox"): 85, ("iPhone", "Safari"): 15},
            "work": {("Windows", "Firefox"): 98, ("iPhone", "Safari"): 2},
            "phone_network": {("iPhone", "Safari"): 98, ("Windows", "Firefox"): 2},
        },
        "providers": {"home": "Cellcom", "work": "Bezeq", "phone_network": "Partner"},
        "usual_hour": 16.0,
        "hour_spread": 1.0,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu"],
        "logins_per_day": 3,
        "mistype_percent": 5,
        "new_ip_percent": 3,
        "trips": None,
    },
    "user_14": {
        "description": "Field technician, phone only",
        "home_city": "Haifa",
        "work_city": "Netanya",
        "places": {"home": 10, "work": 10, "phone_network": 80},
        "devices": {
            "home": {("Android", "Chrome"): 80, ("Android", "Firefox"): 20},
            "work": {("Android", "Chrome"): 90, ("Android", "Firefox"): 10},
            "phone_network": {("Android", "Chrome"): 85, ("Android", "Firefox"): 15},
        },
        "providers": {"home": "Partner", "work": "Cellcom", "phone_network": "Golan Telecom"},
        "usual_hour": 12.0,
        "hour_spread": 3.0,
        "usual_days": ["Sun", "Mon", "Tue", "Wed", "Thu"],
        "logins_per_day": 4,
        "mistype_percent": 15,
        "new_ip_percent": 20,
        "trips": None,
    },
    "user_15": {
        "description": "Works US hours",
        "home_city": "Kfar Saba",
        "work_city": "Tel Aviv",
        "places": {"home": 60, "work": 35, "phone_network": 5},
        "devices": {
            "home": {("MacBook", "Chrome"): 95, ("iPhone", "Safari"): 5},
            "work": {("MacBook", "Chrome"): 97, ("iPhone", "Safari"): 3},
            "phone_network": {("iPhone", "Safari"): 95, ("MacBook", "Chrome"): 5},
        },
        "providers": {"home": "Cellcom", "work": "Partner", "phone_network": "Cellcom"},
        "usual_hour": 18.5,
        "hour_spread": 1.5,
        "usual_days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
        "logins_per_day": 3,
        "mistype_percent": 4,
        "new_ip_percent": 7,
        "trips": None,
    },
}
