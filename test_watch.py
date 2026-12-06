from bs4 import BeautifulSoup
import watch

soup = BeautifulSoup(open("fixtures/vox_20261222.html").read(), "html.parser")
ss = watch.parse(soup, "20261222")
print(len(ss), "doomsday sessions;", sum(1 for s in ss if s[2] == "MAX" and s[5]), "bookable MAX")
assert ss and all(len(s) == 6 for s in ss)
bookable = [s for s in ss if s[5]]
unavail = [s for s in ss if not s[5]]
assert bookable and unavail, "fixture should have both"
assert all(s[5].endswith("/booking/" + s[0]) for s in bookable)
print(sorted({(s[2], bool(s[5])) for s in ss}))
assert len({s[1] for s in ss}) >= 2, "expected 2+ cinemas"
assert watch.cinemas(soup) == ["city-centre-almaza", "mall-of-egypt"]
assert len(watch.dates(soup, "20261222")) > 3
prem = [s for s in bookable if s[2] in watch.FORMATS]
assert prem, "fixture needs a bookable premium session"
ordered = sorted(prem, key=watch.sort_key)
assert ordered[0][2] == "MAX"
print(watch.message(ordered[:3]))
print("ok")

seats = BeautifulSoup(open("fixtures/vox_seats.html").read(), "html.parser")
print("back seats free:", watch.back_seats(seats))
assert watch.back_seats(seats) == 0, "only row L is free in the fixture, and L is the FRONT row (next to the screen)"
