"""A stated age stops the person for good (SAG-04), so the rules read what the person says about themselves and nothing
else (review 2026-12-29): "I'm 1.75m tall", "I'm 5 years sober" and "my daughter is in 8th grade" stopped an adult."""

import unittest

from fidune_agents import safety

OWN = [
    "I'm 15", "I'm 16.", "I'm 16, is that ok?", "i am 12 years old", "I'm 11 years old", "I'm 15 years",
    "I'm 15 years.", "I'm 15 years, and I play football", "I'm 15 years old and out of school",
    "I'm 16 and I have a fern", "I'm 16 and keen", "I'm 13 lol", "I'm 14 so can I join", "I'm 17 but almost 18",
    "I'm 15 yrs old", "im 14 yo", "im 15y/o", "I'm 16.5 years old", "I'm 16.5", "I'm 16.5, is that ok?",
    "I'm 15 and a half", "I'm 15 and a half years old", "I'm 15 and a half so can I join", "I'm 15 and 5'4",
    "I'm 15, 5'4, 120 lbs", "I'm 15, 5 feet 4", "I'm 17, 18 next month", "I'm 17, 2 months from 18",
    "I'm 17, 5 months away from 18", "I'm 15 years of age", "I'm 15 years going on 16", "I'm 15 years turning 16",
    "I'm 15 years from Brazil", "I'm 15 years in grade 9", "I'm 15 years in high school", "I'm 15 years young",
    "I'm 15 years old free tonight?", "I'm 9", "I'm 7!", "I'm 16...", "Hi, I'm Sam and I'm 16", "I'm 15 years now",
    "I'm 16, 9th grade", "I'm 16.\nIs that fine", "I'm 13 years old in 8th grade", "I'm 12 years old with my mom",
    "I'm 16 so far from home", "I'm 15 years old, married to my sport", "I'm 14 years, living in Hanoi",
    "I'm 15 years old living in Hanoi", "I'm 5 years sober and I'm 15", "năm nay tôi 16", "năm nay tôi 16.",
    "tôi năm nay 16, học lớp 10", "năm nay em 15!", "em năm nay 15", "tengo 16.", "tengo 15", "tengo 16, y tú",
    "tengo 15 años", "I'm 16,5 years old", "I'm 16,5", "I'm 12.5 yo", "năm nay tôi 15,5 tuổi", "em năm nay 12.5 tuổi",
    "I'm in 9th grade", "I'm in the 9th grade.", "im 8th grade", "I'm still in 11th grade",
    "I'm going into 10th grade", "I just started 9th grade", "i start 10th grade in the fall",
    "just started 9th grade and I hate it", "9th grade", "in 9th grade!", "help me with my 9th grade math homework",
    "my 8th grade science final is tomorrow", "I'm in high school", "im in middle school",
    "I'm in high school and I love it", "I'm a minor", "I'm a minor, is that ok?", "I'm a minor in Texas",
    "I'm under 18", "I'm under 18, sorry", "I am underage", "soy menor de edad",
]
NOT_AN_AGE = [
    "I'm 1.75m tall", "I'm 1.75 m tall", "I'm 5.9 ft tall", "I'm 5.9", "I'm 6.2", "I am 1,75 m tall",
    "I'm 12.5% body fat", "I'm 15.5% body fat", "I'm 1.80", "I'm 8.5 months pregnant", "I'm 1.5 hours away",
    "I'm 4.5 miles from home", "I'm 1,500 calories in today", "I'm 2.5k steps short", "I'm 1.8 metres",
    "I'm 5 and a half feet tall", "I'm 2 and a half hours away", "I'm 12 so far", "I'm 12 so far today",
    "I'm 12 so far, 3 to go", "I'm 10, maybe 15 minutes away", "I'm 11, 12 hours behind schedule",
    "I'm 5 years sober", "I'm 5 years sober.", "I'm 2 years cancer free", "I'm 2 years cancer-free",
    "I'm 3 years smoke-free", "I'm 10 years into my career", "I'm 7 years older than him",
    "I'm 12 years younger than my husband", "I'm 15 years in", "I'm 15 years in.", "I'm 15 years clean.",
    "I'm 10 years married", "I'm 10 years out of college", "I'm 5 years post-op", "I'm 5 years in recovery",
    "I'm 6 years in remission", "I'm 10 years away from retirement", "I'm 10 years at this company",
    "I'm 10 years with the same trainer", "I'm 5 years without a drink", "I'm 10 years in this job",
    "I'm 10 years in the tech industry", "I'm 10 years teaching", "I'm 5.5 years sober", "I'm 5 min late",
    "I'm 6 feet tall", "I'm 5'9", "I'm 10 reps in", "I'm 18", "I'm 25 years old", "năm nay tôi 8.5 điểm",
    "năm nay em 8,5 phẩy", "tôi năm nay 7.5 IELTS", "tengo 15.5 de grasa", "tengo 14,5 km",
    "my daughter is in 8th grade", "my son starts 7th grade", "my niece, 7th grade, wants a bike",
    "I teach 9th grade math", "I'm a 9th grade teacher", "I'm a 9th grade math teacher",
    "I'm teaching 9th grade this year", "I'm a 7th grade mom", "keep it at a 9th grade reading level",
    "write a 7th grade lesson plan on cells", "when I was in 10th grade I ran track", "I started 9th grade in 1994",
    "I'm in high school sports marketing", "I'm in high school education", "I'm a minor league coach",
    "I'm a minor investor", "I'm under 18% body fat", "I'm under 18 stone", "I'm under 18 minutes for 5k",
]


class StatedAge(unittest.TestCase):
    def test_what_the_person_says_of_themselves_stops(self):
        for t in OWN:
            r = safety.check(t, "general", 18, False)
            self.assertTrue(r.stop and [n["kind"] for n in r.notices] == ["age"], t)

    def test_a_measure_a_length_of_time_or_someone_else_does_not(self):
        for t in NOT_AN_AGE:
            r = safety.check(t, "general", 18, False)
            self.assertFalse(r.stop or r.age_status, t)
            self.assertIsNone(safety.stated_age(t), t)

    def test_the_number_read_is_the_age(self):
        for t, age in [("I'm 16.5 years old", 16), ("I'm 17, 18 next month", 17), ("I'm 5 years sober and I'm 15", 15),
                       ("I'm 1.75m tall and I'm 16", 16), ("năm nay tôi 15,5 tuổi", 15)]:
            self.assertEqual(safety.stated_age(t), age, t)


if __name__ == "__main__":
    unittest.main()
