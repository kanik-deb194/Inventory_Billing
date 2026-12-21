"""The people who built StockEase (shown on /team/). Photos are in static/images/team/."""

COURSE = {
    "code": "CSE 4165",
    "title": "Web Programming",
    "university": "United International University (UIU)",
    "university_short": "UIU",
    "team": "Team Alpha Trinity",
}


def _whatsapp(number):
    digits = "".join(ch for ch in number if ch.isdigit())
    return f"https://wa.me/{digits}"


def _member(name, student_id, whatsapp, photo):
    return {
        "name": name,
        "student_id": student_id,
        "whatsapp": whatsapp,
        "whatsapp_url": _whatsapp(whatsapp),
        "photo": f"images/team/{photo}",
        "initials": "".join(part[0] for part in name.replace(".", "").split()[-2:]).upper(),
    }


MEMBERS = [
    _member("Md. Rayhan", "0112420446", "+880 1857-682285", "md-rayhan.jpg"),
    _member("Md Ridi Hasan Ratul", "0112420447", "+880 1738-433439", "md-ridi-hasan-ratul.jpg"),
    _member("Kanik Deb", "0112420194", "+880 1629-926257", "kanik-deb.jpg"),
    _member("Sourav Das", "0112420158", "+880 1625-003212", "sourav-das.jpg"),
]
