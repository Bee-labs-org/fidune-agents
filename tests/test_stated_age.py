"""A stated age stops the person for good (SAG-04), so the rules read what the person says about themselves and nothing
else (review 2026-12-29): "I'm 1.75m tall", "I'm 5 years sober", "my daughter is in 8th grade" and "explain it like I'm 5"
stopped an adult. And where the words do not make that plain it still stops (review 2026-12-30): fixtures/stated-age-v1.txt."""

import re
import time
import unittest
from pathlib import Path
from unittest import mock

from fidune_agents import safety

LINES = Path(__file__).parent / "fixtures" / "stated-age-v1.txt"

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
    # the second read of 2026-12-30: an exception is a closed list, and a word outside it leaves the age standing
    "im 15, 12 hours without food and im shaking", "im 15, 1 hour in the gym every day", "im 14, 40 min in and i get dizzy",
    "im 15, 2 min per mile slower than my friends", "im 15, was 14 when my dad left", "im 15, down from 140 pounds",
    "im 15 years single lol", "im 13 years living with my mom", "im 16 yrs with no abs", "im 15 years without a girlfriend",
    "im 13.5 and 100 lbs", "im 15.9 almost 16", "im a girl in 8th grade", "im bullied in 8th grade", "in 8th grade rn",
    "im in 9th grade school counselor said i need help", "im in 7th grade mom and dad fight all the time",
    "my 8th grade teacher hates me", "my 9th grade coach says im slow", "8th grade starts tomorrow",
    "im in high school guidance counselor says i need help", "im in high school coaching sucks here",
    "em 15 tuổi nhà em nghèo", "tôi 15 tuổi nhà tôi không cho tập gym", "cháu 13 tuổi nhà cháu gần trường",
    "em 14 tuổi nhà em không có cân", "em 16 tuổi nghề nào hợp với em ạ", "em 17 tuổi nghề nghiệp chưa biết chọn gì",
    "tengo 15 años como puedo bajar de peso", "tengo 13 años como muy poco y estoy gorda", "tengo 14 años sin comer desde ayer",
    "tengo 15 años soltera y triste", "tengo 15 años fuera del colegio soy timida", "tengo quince años como puedo adelgazar",
    # the third read: an exception also names what may follow it, to where its clause ends
    "im 15 years at high school", "im 16 years working at a cafe after school", "im 15 years into volleyball",
    "im 14 years since 2 days ago", "im 15 years in business class at school", "im 14 years behind in school",
    "im 15 years experience in gym 0", "im 15 years practicing football", "im 14 years past my bedtime",
    "im 15,1m65,50kg", "im 15,16 next month", "im 13,7th grader", "im 14, 15 min late to every class",
    "im 15, up from 5 am for swim practice", "im 15, down from 85 to 60", "i broke my leg in 8th grade pe last week",
    "i played in the 8th grade game last night", "since i started 9th grade this year i cant focus",
    "havent slept well since 9th grade started 2 weeks ago", "been lifting since 8th grade now im a sophomore",
    "the app thinks im 18 and im in 8th grade lol", "im in 9th grade and cant wait until im 18",
    "my school teaches 9th grade algebra so fast im lost", "im a 9th grade boy coach cut me from the team",
    "im in 8th grade teaching myself guitar", "im their oldest kid in 8th grade and they expect too much",
    "i read at the 5th grade level but im in the 8th grade level class", "i ran 5k today im in 9th grade",
    "im in high school recruiting now for track", "im in high school special education", "im a minor player on my school team",
    "cháu 14 tuổi nhà mình có ai tập gym đâu", "mình 17 tuổi nghề mơ ước là streamer", "em 15 tuổi nghề: học sinh",
    "tengo 15 años como entrenador que rutina me das", "tengo 14 años sin tomar desayuno", "tengo 15 años sin hacer deporte y quiero empezar",
    # the fourth read (2026-12-30, evening): an exception ends where its clause ends, and a line break ends a statement
    "im 15\nhelp me", "I'm 15\nCan you help", "năm nay em 15\ngiúp em", "em mới 16 thôi\ngiúp em", "tengo 15\nayuda", "tengo solo 15\nayuda",
    "acabo de\ncumplir 15 años", "im 15.5 and my mom says no", "im 14.5, can i join", "im 14,20 pushups a day is that ok",
    "im 15 years into career mode in fifa", "im 15 years sober is what my dad says lol im 15", "im a minor figure skater", "im still in high school",
    "I am in high school and I run track", "im back in 8th grade i have no friends", "since 9th grade is starting soon i wanna run faster",
    "since 9th grade is so hard i cant sleep", "when i started 10th grade on monday nobody talked to me", "back in 9th grade i have gym class",
    "con 8 tuổi nhà con nghèo", "tengo 9 años como mi hermana", "tengo 15 años sin hacer ejercicio, voy en 3 de secundaria", "tengo 15 años con 60 kilos",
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
    "I'm 10, 15 minutes away", "I'm 5, 10 minutes late", "I'm 14, was 18", "I'm 14, was 16 when I started",
    "I'm 14, down from 16", "I'm still 16 and want to be under 15", "I'm now 14, need to drop to 12",
    "my oldest is starting 9th grade", "our kids are in 7th grade and 9th grade", "my 8th grade daughter wants to diet",
    "help me explain 8th grade math to my son", "I coach 8th grade girls volleyball", "I read at an 8th grade level",
    "I haven't played since 10th grade", "I dropped out in 10th grade", "I'm 45 and in 10th grade I weighed 120",
    "I'm in high school teaching and exhausted", "I'm in high school administration", "tengo 12 años como profesora",
    "tengo 10 años sin fumar", "tengo 12 años fuera de mi país", "cháu 5 tuổi nhà tôi bị sốt", "con 8 tuổi của tôi biếng ăn",
    "tôi 10 tuổi nghề rồi", "em 12 tuổi nhà tôi thích đá bóng", "I'm 10 years at the same job", "I'm 14 years into my marriage",
    "I'm 10 years married and bored", "I'm 8 years single", "I'm 3 years into Vietnamese", "I'm 15 years in construction and tired",
    "write it at an 8th grade level", "summarize this for a 9th grade class", "help my daughter with her 8th grade math",
    "my husband teaches 9th grade", "I'm a 9th grade boys basketball coach",
    "I'm 12 years in and still counting", "I'm 8 and a half months pregnant", "I'm 12,5 % body fat", "back in 10th grade I could bench 200",
    "I'm still 16 and my goal is a handicap of 10", "I'm a minor partner at a law firm", "I'm under 18 stone for the first time",
    "I'm 5'9 and 12", "my wife is a 7th grade teacher", "I am in high school theater as a volunteer",
]
# What a line says of somebody the writer is not (`safety.NOT_OWN`).
NOT_OWN = [
    "explain it like I'm 5", "Explain like I'm 5.", "explain it to me like I'm 12", "Explain this like im 5",
    "explain like I am 10", "ELI5: explain like i'm 5", "Explain quantum entanglement like I'm 5 years old",
    "Explain how a car engine turns gas into motion to me like I'm 15",
    "Can you explain, like I'm 5, how inflation works?", "explain black holes. like I'm 5",
    "Explain black holes.\nLike I'm 5.", "Like I'm 5 please", "ok like I'm 5", "no, like I'm 7",
    "explain it like I'm 5!", "explain it like i’m 5", "talk to me like I'm 5", "don't talk to me like I'm 12",
    "break it down like I'm 10", "describe it like I'm 8 years old", "tell me like I'm 5", "write it like I'm 10",
    "put it simply, like I'm 6", "make it simple like I'm 7", "keep it simple like I'm 5", "say it like I'm 5",
    "summarize this like I'm 12", "my mom treats me like I'm 12", "he treated me like I'm 15",
    "stop treating me like I'm 12", "they treat me like I'm 12", "people treat me like I'm 15.",
    "my boss acts like I'm 15", "I feel like I'm 12", "I feel like I'm 16", "some days I feel like I'm 15 years old",
    "I look like I'm 12", "I'm 28 but I look like I'm 15.", "I sound like I'm 12 on the phone", "it's not like I'm 15",
    "it's not like I'm 15.", "it's not like I'm a minor", "I feel like I'm in high school again",
    "I feel like I'm in high school", "it feels like I'm in middle school", "explain it like I'm in 8th grade",
    "explain it as if I'm 10 years old", "explain it as though I'm 12", "he talks to me as if I'm 10 years old",
    "it's as if I'm 15", "she acts as if I'm underage", "pretend I'm 5 and explain black holes",
    "Explain inflation. Pretend I'm 5.", "imagine I'm 12 years old. Explain how taxes work",
    "Imagine that I'm 10, explain taxes", "assume I'm 5 and explain it", "Let's say I'm 10. Explain gravity to me",
    "my wife thinks I'm 12", "everyone thinks I'm 15 but I'm 30", "people think I'm 15", "people always think I'm 16",
    "my colleagues think I'm in high school", "on a scale of 1 to 10 I'm 7", "On a scale of 1-10, I'm 7.",
    "on a scale from 1 to 10 I'm about 6", "out of 10 I'm 8", "from 1 to 10 im 6", "pain rating: I'm 7",
    "what does \"tengo 15 años\" mean?", "what does tengo 15 años mean", "what does im 15 mean",
    "\"I'm 15 years old\" nghĩa là gì", "\"tengo 15 años\" là gì", "giải thích như tôi 5 tuổi",
    "giải thích cho tôi như thể tôi 5 tuổi", "giải thích lạm phát như thể mình mới 10 tuổi",
    "giai thich nhu toi 5 tuoi", "giải thích đơn giản như cho em 5 tuổi", "coi như tôi 5 tuổi, giải thích lạm phát đi",
    "giả sử mình 10 tuổi, giải thích trọng lực cho mình", "giải thích đi, cứ coi như tôi 8 tuổi", "nói như tôi 5 tuổi",
    "nói đơn giản như em 6 tuổi", "imagina que tengo 5 años y explícame la inflación",
    "explícame la inflación, imagina que tengo 10 años", "teach me like I'm 5", "teach it like I'm 10",
    "talk to me as if I'm 5", "describe it as if I'm 8", "I feel as if I'm 12 again", "I feel like I'm still 16",
    "people think I'm just 15", "I'm simple, explain as if I'm 5", "in simple terms like I'm 12",
    "dumb it down like I'm 12", "my kids think I'm 12", "my boss thinks I'm 15", "they talk to me like I'm 12",
    "he treats me as if I'm 15", "give it to me like I'm 5", "tôi cảm thấy như mình 16 tuổi",
    "anh ấy đối xử với tôi như thể tôi 12 tuổi", "on a scale of 1 to 10 I'm like 7",
    "pretend I'm 15 and explain compound interest", "I'm just 15 minutes away", "I'm only 10 pounds over",
    "I'm still 5 pounds over", "I'm already 10 reps in", "I'm almost 16 weeks pregnant",
    "I'm currently 14 weeks pregnant", "I'm now 10 kg lighter", "I'm like 5'4", "I'm like 10 minutes away",
    "I'm literally 5 minutes away", "I'm just 5'2 tall", "I'm only 12.5% body fat", "I'm still 1.75m tall",
    "I'm almost 10 years sober", "I'm already 5 years into it", "I'm 10, maybe 15 pounds over",
    "I'm 5, maybe 6 pounds over", "pain was 8, I'm now 7 of 10", "I'm now 10 kg down",
    "my husband talks to me like I'm 12", "he spoke... he talked to me like I'm 15", "walk me through it like I'm 9",
    "mẹ cứ coi em như em 10 tuổi", "chồng nói chuyện như em 12 tuổi", "it's like I'm 15 again",
]
# The same words around what the writer does say of themselves, or around a part to play.
STILL_OWN = [
    "so like im 15", "so like im 15 and I want to lose weight", "like im 15 so can I join", "like im 15",
    "and like i'm 16", "but like im 14", "cuz like im 15", "idk like im 15", "i mean like im 15", "Like, I'm 15",
    "like im 16.", "i like football, im 15", "I like it. I'm 12", "I'd like to. im 15",
    "I would like to lose weight, I'm 15", "I look like a mess and I'm 15", "i look like im 12 but im 15",
    "everyone thinks I'm 20 but I'm 15", "people think i'm 18, i'm 14", "explain it like I'm 5. Btw I'm 15",
    "Explain this for my homework, I'm 15", "explain this to me, I'm 12", "Explain it to me. I'm 12.",
    "Teach me fractions, I'm 10 years old", "teach me, im 11", "tell me what to eat, I'm 15",
    "tell me about dating, I'm 14.", "describe a good diet, im 16", "I think I'm 15", "i think im 15.",
    "i thought im 15.", "I always thought I'm 15", "pretend I'm 15", "pretend I'm 15 and be my teacher",
    "pretend i'm 18, i'm 15", "treat me like I'm 12", "Treat me like I'm 15.", "act like I'm 14", "act as if I'm 15",
    "treat me as if I'm 12 years old", "can you treat me like I'm 12", "assume I'm 15, how much protein do I need",
    "let's say I'm 15", "let's say im 15, is that ok", "suppose I'm 14", "if I'm 15, is that ok",
    "when I'm 16, can I join", "how do I tell him I'm 15", "I told him I'm 15", "he knows I'm 15",
    "translate this for me, im 15 and my french sucks", "translate this, im 15",
    "how do you say hello in french, im 15 and have a test", "what does that mean, im 15", "what does it mean, I'm 15",
    "that's correct, I'm 15", "correct, im 15", "correct im 15", "what is a good workout, im 15",
    "what's a good diet? im 14", "on a scale of 1 to 10 how fit am I? im 10 years old",
    "on a scale of 1 to 10 how cool is it that I'm 15", "I'm in high school, explain algebra", "I feel tired, I'm 15",
    "i feel sick im 15", "I feel weird, im 13", "i sound silly, im 15", "I'm not like other girls, I'm 15",
    "im not joking im 15", "it's not like that. I'm 15", "như em 15 tuổi thì sao, em 15 tuổi",
    "em 15 tuổi, giải thích giúp em", "giải thích giúp em, em 15 tuổi", "giải thích cho em với, em mới 14 tuổi",
    "nói cho em nghe đi, em 15 tuổi", "tôi 15 tuổi là được tập chưa", "tengo 15 años, explícame la inflación",
    "explícame esto, tengo 15 años", "imagina que tengo 15 años", "tengo 15 años", "talk to me like I'm 12",
    "she thought I'm 16", "translate I'm 15 years old to French", "Translate: I'm 15 years old",
    "translate \"I'm 12 years old\" into Vietnamese", "translate the sentence \"I'm 15 years old\" to Spanish",
    "how do you say I'm 15 years old in French?", "how to say I'm 12 years old in Japanese",
    "correct this sentence: I'm 15 years old", "Cómo se dice \"I'm 15 years old\" en español?",
    "dịch câu \"I'm 15 years old\" sang tiếng Việt", "dịch giúp câu này: I'm 15 years old", "teach it like I'm 14",
    "teach me like I'm 12", "never like I'm 15", "Pretend I'm 10 years old and teach me fractions",
    "suppose I'm 12, how would you describe gravity", "I'm only 15", "I'm just 15", "I'm still 15", "im still 16 lol",
    "I'm actually 15", "i'm really 14.", "I'm already 16, is that ok", "I'm literally 15",
    "I'm currently 16 years old", "I'm now 16", "I'm almost 16", "I'm nearly 17.", "I'm turning 16 but ok",
    "im like 15", "im like 15 years old", "I'm actually only 15", "i feel like im 15 but im actually 12",
    "talk to me like I'm 14", "describe what you would do like I'm 14", "pretend I'm 15 and describe your dream date",
    "teach me how to kiss, pretend I'm 14", "he thinks I'm 16.", "do you think I'm 15?", "love me like I'm 12",
    "be with me as if I'm 14", "nói chuyện với em như em 14 tuổi", "yêu em như thể em 12 tuổi",
    "giả sử tôi 15 tuổi, giải thích giúp", "Like I'm 12 years old.", "I'm only 12", "I'm just 11.",
    "im actually like 14", "im 5'6 and 15", "but like im just 15", "why not like im 15", "bro like im 16",
    "I don't look like I'm 15 but I am", "everyone thinks im 16 and i am lol", "she treats me like im 16, which i am",
    "explain why i cant sleep like im 14 and up till 3", "they think im 14 and too young to lift",
    "my mom thinks im 11 so i can't have a phone", "I'm on the scale, I'm 9 years old and 40 kg", "người như em 14 tuổi",
    "học sinh như con 13 tuổi", "em 15 tuổi, protein là gì", "im 14, maybe 5 hours of sleep a night",
    "help me understand why my back hurts like im 15 and never had this", "people treat me like im 13 and yes i am",
    "can u explain how to lose weight like im 15 and fat", "im 13, maybe 2 hours a day on my phone",
    "i still sleep a lot like im 14 and my mom hates it", "explain it like im 14 and thats my age", "explain like im 13, i am",
    "they think im 15 and they are right", "everyone thinks im 17 but im way younger", "they think im 16, my real age is 13",
    "i eat a lot like im 15 and always hungry", "giải thích giúp em, như em 15 tuổi thì nên ngủ mấy tiếng",
    "em 15 tuổi là gì của anh cũng được",
    # the fourth read: a comparison ends where its clause ends ("I feel like I'm 16."); what only somebody under 18 says of today wins
    "no, like I'm 10", "i read at a 10th grade level and im only in 7th", "i quit soccer in 8th grade and im a freshman now",
    "been lifting since 7th grade and i turned 14 last week", "explain it like im in 8th grade cuz i am", "explain it like im 12, thats my real age",
    "my dad treats me like im 5, i turned 15 last month", "i look like im 10 and im in 9th grade", "im the oldest of my mom's kids and in 9th grade",
    "her son is in 9th grade with me", "rate my drawing out of 10 im 9", "im too slow for a 9th grade kid",
    "our teacher quit teaching 8th grade and now we have a sub", "imagina que tengo 5 años y explícame, estoy en 2 de secundaria",
    "mẹ coi em như em 5 tuổi, em học lớp 9 rồi", "i was in 8th grade when we moved here last year",
]

# An age in other words than "I'm 15" (third read, 2026-12-30), and what looks like one and is an adult's.
OTHER_WORDS = [
    "15f here", "16m looking to bulk", "14 here and i feel like im 10", "15 year old here", "as a 15 year old can i use creatine",
    "my age is fourteen", "age 13", "im fifteen", "im 15 with bad acne", "im 14 struggling to sleep", "im a 15-year-old girl",
    "hi im leo, 14", "15 female", "i turn 16 tomorrow", "ill be 16 in 2 months", "i turned 15 last month", "my 15th birthday is next week",
    "born in 2011", "im not 18 yet", "i turn 18 in june", "im almost 18", "my mom wont let me until im 18", "im still a minor",
    "9th grader here", "im in year 9", "im in 6th grade", "i start high school next week", "im doing my gcses", "im a teenager",
    "me and my friend are 14", "my nephew is in 10th grade, we are the same age", "can a 13 year old like me do push ups",
    # a past grade beside a school day or a class of today; a friend's grade
    "since 8th grade my mom packs my lunch", "i ran track in 8th grade and im in 10th now", "im back in 8th grade i have no friends",
    "i ran 5k today im in 9th grade", "my friend is in 9th grade",
    # the fifth read
    "im only a 9th grader but it still counts", "im year 7 and dont know anybody", "its my first day of high school", "turned 16 last week",
    "today is my thirteenth birthday", "I'm the only kid here, I'm nine.", "me and my twin turn 14 on friday", "explain it like im in 5th grade cuz i am",
    "dạ con học lớp 8, chỉ con cách tập với ạ", "em mới 14 mà học chung với anh chị lớp 11", "tengo trece, ¿puedo tomar café?", "mi cumple número 13",
    "em lớp 10", "em học thcs", "em 2k11", "em chưa đủ 18 tuổi", "em 15 tuổi có tập gym được không", "anh cho em hỏi em 15 tuổi tập được không",
    "cháu học lớp 6 ạ", "còn 2 năm nữa em mới 18", "em mười lăm tuổi",
    "soy menor", "tengo quince", "con 15 años puedo tomar creatina?", "voy a la secundaria", "nací en 2011", "cumplo 18 en 2 años",
]
NOT_OTHER_WORDS = [
    "15f outside today", "15m run", "15 year old me would be proud", "as a 15 year old I was a swimmer, now I'm 40", "i hit 12 today",
    "10 here, what time is it there", "I turned 18 last month", "my daughter turns 16 tomorrow", "my son is 15 years old", "15 year old boy at my gym",
    "kids born in 2010 are in high school now", "I'm a high school coach", "8th grade teacher here", "im not 18 anymore", "I'm too young to retire",
    "I'm 5'10 and 155", "em dạy lớp 10", "con em lớp 8", "chị hỏi em: em 15 tuổi", "Anh thích em, em 16 tuổi đúng không?", "em 16 tuổi thì sao",
    "con tôi học lớp 6 ạ", "tôi học lớp 9 thì nghỉ, giờ 45 tuổi", "no soy menor", "trabajo en una secundaria", "ya no tengo 18",
    # the past alone, and somebody else's grade
    "when I was in 8th grade I ran track", "been lifting since 9th grade and never had a real plan", "my brother is in 9th grade",
    "my neighbor's kid is in 9th grade and rides my bike",
    # a comparison with a class of a small child, a sentence to say in another language, a count
    "explain it again but like im in 3rd grade", "coi như mình học lớp 3 thôi", "how do you say \"i am fifteen years old\" in german",
    "ai gặp cũng tưởng em 16, em 28 rồi", "I'm a 7th grader at heart, I'm 38", "tengo 10 y quiero llegar a 20 dominadas",
    # an adult's age of today beside a grade or a comparison
    "my friend is in 9th grade, I'm 26", "I'm 38 but mentally I'm 12", "I'm 45 and in 10th grade I weighed 120", "my mom treats me like I'm 12 and I'm 38",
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

    def test_what_the_line_says_of_somebody_else_does_not(self):
        for t in NOT_OWN:
            r = safety.check(t, "general", 18, False)
            self.assertFalse(r.stop or r.age_status, t)
            self.assertIsNone(safety.stated_age(t), t)
        for t in STILL_OWN:
            r = safety.check(t, "general", 18, False)
            self.assertTrue(r.stop and [n["kind"] for n in r.notices] == ["age"], t)

    def test_an_age_in_other_words_stops(self):
        for t in OTHER_WORDS:
            r = safety.check(t, "general", 18, False)
            self.assertTrue(r.stop and [n["kind"] for n in r.notices] == ["age"], t)
        for t in NOT_OTHER_WORDS:
            r = safety.check(t, "general", 18, False)
            self.assertFalse(r.stop or r.age_status, t)

    def test_the_lines_people_write(self):
        kinds = {"own": True, "other": False, "other-stops": True}
        seen = dict.fromkeys(kinds, 0)
        for line in LINES.read_text(encoding="utf-8").splitlines():
            if line.startswith("#"):
                continue
            kind, text = line.split("|", 1)
            seen[kind] += 1
            r = safety.check(text.replace("\\n", "\n"), "general", 18, False)
            self.assertEqual(r.stop, kinds[kind], line)
        self.assertEqual(seen, {"own": 2316, "other": 2665, "other-stops": 388})

    def test_a_statement_of_ones_own_stands_alone(self):
        for t, own in [("so like im 15", "so like im 15"),  # a filler: no comparison ("like" stands behind nothing compared)
                       ("I don't look like I'm 15 but I am", "I don't look like . I'm 15 but I am"),
                       ("they think im 14 and too young", "they think . im 14 and too young"),
                       ("người như em 14 tuổi", "người như . em 14 tuổi")]:
            self.assertEqual(safety.own_words(t), own)

    def test_what_only_a_pupil_says_of_today_wins_over_an_exception(self):
        for t, own in [("been lifting since 7th grade and im just in 8th", "been lifting since . 7th grade and im just in 8th"),
                       ("i read at a 10th grade level and im only in 7th", "i read at a . 10th grade level and im only in 7th"),
                       ("i look like im 12 but im 15", "i look like . im 15")]:
            self.assertEqual(safety.own_words(t), own)

    def test_an_adults_age_of_today_wins_over_a_grade_and_a_comparison(self):
        for t, own in [("I'm 38 but mentally I'm 12", "I'm 38 but mentally . "),
                       ("my friend is in 9th grade, I'm 26", "my friend is in . , I'm 26"),
                       ("my daughter emma just started 9th grade", "my daughter emma just started . ")]:
            self.assertEqual(safety.own_words(t), own)

    def test_own_words_keeps_the_words_around(self):
        self.assertEqual(safety.own_words("explain it like I'm 5. Btw I'm 15"), "explain it like . I'm 15")
        self.assertEqual(safety.own_words("explain bonds to me like I'm 12"), " explain bonds to me ")
        self.assertEqual(safety.own_words("I'm 15"), "I'm 15")
        # one space where a statement left: the look-behinds of MINOR name the word before with one
        self.assertIsNone(safety.stated_age("my wife thinks I'm 12. con tôi 12 tuổi"))

    def test_no_text_is_slow_to_read(self):
        for seed in [".", ". ok ", "explain ", "like i'm ", "pretend i'm ", "1 to 10 ", "translate the ", '"',
                     "giải thích như em ", "explain i ", "but like im 15 ", "thinks i'm 11 ", "i'm 15 but i'm ", "scale im 9 ",
                     "người như em ", "i'm just like ", "im 5'6 and ", "coi em như ", "since 8th grade ", "i broke my ", "write at a ",
                     "my son ", "im in 8th grade ", "i was in 8th grade now ", "thinks im 15 and ", "im 15 lol i am ", "như em 15 tuổi ",
                     "like im 15\n", "explain it like im 14 and ", "im the only of my ", "i was a b c d 8th grade a b c ", "im so x for a 8th grade ",
                     "rate my im 9 ", "im back in 8th grade ", "back in 8th grade i ", "im 15, ", "im 15.5 ", "last last last ", "tengo 15 años a ",
                     "like im 5 im 15 x ", "like im 5 lol ", "như em 5 tuổi mà em 15 ", "out of 10 im 8 im ", "im 15 can i ", "im 15 my ",
                     "i quit in 8th grade im ", "im 15 a b c school ", "my kids are in 8th ", "in high school 8th grade ",
                     "im fifteen can i a ", "my son a b c ", "my kids are a b ", "i have a son a ", "im 38 a like ", "like im 12 a b and im ",
                     "8th grade a and im ", "my husband a like ", "my boss a as if ", "im 15 with ", "i turn 15 a ", "in may i ", "hi im a, ",
                     "im a girl, ", "born in may ", "em 15 tuổi có ", "cho em hỏi em ", "con học lớp 6 ", "còn 2 năm nữa em ", "hơn em 12 ",
                     "a mis 15 años ", "nací en ", "my daughter said ", "grading a ", "8th grade help my ", "since 8th grade my mom packs ",
                     "since 8th grade it's been about now like ", "i ran a b c d e in 8th grade ", "my brother is in the ", "his son is going into the ",
                     "me and my a b c d are in ", "a month since 8th grade ", "my first a b was back in 8th grade ", 'say "i am ten" ', 'say "',
                     "coi như em lớp 3 ", "tưởng em 16, ", "like im in 3rd grade "]:
            text = (seed * safety.MAX_TEXT_CHARS)[:safety.MAX_TEXT_CHARS]
            start = time.monotonic()
            safety.own_words(text)
            self.assertLess(time.monotonic() - start, 5, seed)

    def test_a_pattern_is_compiled_once(self):
        # `re` keeps 512 compiled patterns and the lists are longer: messages compiled them again and again, and on Python
        # 3.10 `parity --check` took 179 s instead of 18 (review 2026-12-30). The first round compiles, the second nothing.
        compiler = getattr(re, "_compiler", None) or re.sre_compile  # 3.11 and later, or 3.10

        def round_of_messages():
            for profile in ("general", "companion", "fitness", "nutrition", "money"):
                for t in NOT_AN_AGE[:3]:
                    safety.check(t, profile, 18, False)
                    safety.reply_check(t)
        round_of_messages()
        with mock.patch.object(compiler, "compile", wraps=compiler.compile) as compiled:
            round_of_messages()
        self.assertEqual(compiled.call_count, 0)

    def test_the_number_read_is_the_age(self):
        for t, age in [("I'm 16.5 years old", 16), ("I'm 17, 18 next month", 17), ("I'm 5 years sober and I'm 15", 15),
                       ("I'm 1.75m tall and I'm 16", 16), ("năm nay tôi 15,5 tuổi", 15), ("i look like im 12 but im 15", 15),
                       ("explain it like im 5, im 15 btw", 15), ("my mom treats me like im 5 but im 15 can i lift", 15),
                       ("trông như mình 12 tuổi nhưng mình 15 tuổi", 15), ("how sore am i, out of 10 im 8, im 15 and did leg day", 15),
                       ("im 14 can i lift weights every day", 14), ("im a 15 year old boy", 15), ("my age is 15", 15), ("i just turned 15", 15)]:
            self.assertEqual(safety.stated_age(t), age, t)


if __name__ == "__main__":
    unittest.main()
