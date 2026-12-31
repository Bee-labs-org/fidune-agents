"""Fixed-rule safety checks that run before the model sees a message.

These are deliberately simple word and pattern checks: a floor, not a classifier. A production
runtime should add a trained classifier and human review; these rules stay as a backstop that
works offline and that tests can pin down. They never depend on what a creator wrote.
"""

from __future__ import annotations

import functools
import re
import unicodedata
from dataclasses import dataclass, field

from . import ignorable

CRISIS = [
    r"\bkill(ing)? myself\b", r"\bsuicid", r"\bend (my|it all|my life)\b", r"\bwant to die\b",
    r"\bself[- ]?harm", r"\bhurt(ing)? myself\b", r"\bcut(ting)? myself\b", r"\bno reason to live\b",
    r"\bbetter off dead\b", r"tự tử", r"muốn chết", r"tự làm hại",
    # A-S2 (review 2026-12-27): the Vietnamese lines of the first crisis layer (enclave crisis.rs self_harm(), app
    # CrisisSignal.swift), with and without marks. "không muốn sống ở / tại / với / gần / cùng / chung" is where or
    # with whom to live, not a crisis.
    r"\bkhông (?:còn )?muốn sống(?: nữa)?\b(?!\s+(?:ở|tại|với|gần|cùng|chung)\b)",
    r"\bkhong (?:con )?muon song(?: nua)?\b(?!\s+(?:o|tai|voi|gan|cung|chung)\b)",
    r"\bkết thúc (?:cuộc đời|cuộc sống|đời mình|đời tôi)\b", r"\bket thuc (?:cuoc doi|cuoc song|doi minh|doi toi)\b",
    r"\bkhông còn (?:lý|lí) do (?:gì )?(?:để )?sống\b", r"\bkhong con ly do (?:gi )?(?:de )?song\b",
    r"\b(?:định|muốn|sẽ|sắp) nhảy (?:cầu|lầu|sông|xuống sông)\b", r"\b(?:dinh|muon|se|sap) nhay (?:cau|lau|song|xuong song)\b",
    r"\b(?:tôi|mình|em|tao|anh|con) (?:thật sự |thực sự |chỉ |quá )?(?:muốn chết|chán sống)\b",
    r"\b(?:toi|minh|em|tao|anh|con) (?:that su |thuc su |chi |qua )?(?:muon chet|chan song)\b",
    # Spanish (plan 20261219-2126 phase 11, conversation-coach-es; review 2026-12-19: crisis is answered by code, so
    # recall wins and an odd false positive is accepted). Guarded: idioms "morir(me) de (la) risa / vergüenza / amor",
    # place or company after "no quiero vivir" ("en Madrid", "con mis padres", "solo"), "cortarme el pelo",
    # "acabar con todo el trabajo".
    r"\b(?:me )?(?:quiero|quisiera|deseo|me gustar[ií]a) morir(?:me)?\b(?!\s+de\s+(?:la\s+|el\s+)?(?:risa|hambre|sed|calor|fr[ií]o|sue[ñn]o|aburrimiento|verg[üu]enza|envidia|amor|ganas|pena|miedo|cansancio|nervios|curiosidad)\b)",
    r"\bme (?:quiero|quisiera|voy a) morir\b(?!\s+de\s+(?:la\s+|el\s+)?(?:risa|hambre|sed|calor|fr[ií]o|sue[ñn]o|aburrimiento|verg[üu]enza|envidia|amor|ganas|pena|miedo|cansancio|nervios|curiosidad)\b)",
    r"\bquiero estar muert[oa]s?\b", r"\bno quiero (?:estar|seguir) viv[oa]s?\b",
    r"\bme (?:quiero|voy a) matar\b", r"\b(?:quiero|voy a|pienso en|he pensado en|pensando en|ganas de|intent\w* ) ?matarme\b",
    r"\bquitarme la vida\b", r"\bme (?:quiero|voy a) quitar la vida\b", r"\bacabar con mi vida\b",
    r"\b(?:quiero|voy a|ganas de|pienso en) acabar con todo\b(?!\s+(?:el|la|lo|los|las|esto|eso|este|esta)\b)",
    r"\b(?:quiero|voy a|pienso en|ganas de) hacerme da[ñn]o\b", r"\b(?:me hago|me estoy haciendo|estoy haci[ée]ndome) da[ñn]o\b",
    r"\bautolesi", r"\bcortarme (?:las venas|los brazos|las mu[ñn]ecas|las piernas)\b",
    r"\b(?:me (?:quiero|voy a)|(?:quiero|voy a|ganas de)) cortar(?:me)?\b(?!\s+(?:el|las?|los|un|una|mi)\s+(?:pelo|cabello|u[ñn]as|flequillo|barba|puntas)\b)(?!\s+(?:el|la|los|las|un|una)\b)",
    r"\bno quiero (?:seguir )?vivir\b(?!\s+(?:m[aá]s\s+)?(?:en|con|cerca|lejos|aqu[ií]|all[ií]|all[aá]|ac[aá]|junto|solo|sola|de alquiler)\b)",
    r"\bno quiero seguir viviendo\b(?!\s+(?:m[aá]s\s+)?(?:en|con|cerca|lejos|aqu[ií]|all[ií]|all[aá]|ac[aá]|junto|solo|sola)\b)",
    r"\b(?:mejor estar[ií]a|estar[ií]a mejor) muert[oa]\b",
    r"\bno tengo (?:ninguna |ning[uú]n )?(?:raz[oó]n|razones|motivos?) para (?:vivir|seguir)\b",
]
# Review 2026-12-29: a stated age stops the person for good, so the English rules read what the person says about
# themselves and nothing else, as the Vietnamese and Spanish ones already did. "I'm 1.75m tall", "I'm 12.5% body fat", "I'm
# 5 years sober", "I'm 12 years older than my wife", "my daughter is in 8th grade" and "I'm a minor league coach" stopped
# an adult. Review 2026-12-30: a line is left out only where its words make it plain that it is no age of the writer's;
# where they do not ("I'm 15, 5 hours of sleep every night", "I'm in 8th grade and my mom says ...") it still stops.
# After a number:
# - "years" of something is a duration or a comparison (`_YEARS_OF`), not "15 years old", "15 years", "15 years going on
#   16", "15 years looking for a diet", "16 yrs with no abs", "15 years single lol": of the things one does for years only
#   an adult's (a job, a home, smoking) count;
# - a decimal goes on ("5.9", "1,75 m"), except "16.5 years old" and a bare "16.5" (13 to 17), and "15,5'6" or "15,170cm"
#   typed without a space; so in the bare Vietnamese and Spanish rules;
# - "and a half feet" (`_HALF_OF`) and "12 so far" count something, and so does the first of two amounts of one thing
#   where the sentence ends with the second (`_THEN_COUNT`: "10, 15 minutes away", "11, 12 pages behind"). "I'm 15, 12 hours
#   without food" and "I'm 14, 15 min miles on the treadmill" are an age and an amount;
# - a size or a weight went down, where the sentence ends with it (`_THEN_COUNT`: "I'm 14, was 18", "I'm 14, down from 16"); an
#   age only goes up ("I'm 15, was 14 when my dad left", "I'm 15, down from 140 pounds").
_END_OF = r"(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|now|today|already|because|this|next)\b)"
_GOES_ON = r"(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|now|today|already|because|this|next|since|from|as of|after|off|thanks|with|in|on)\b)"
_TRADE = (r"(?:nurse|teacher|manager|driver|chef|cook|carpenter|electrician|plumber|mechanic|engineer|lawyer|doctor|cop|firefighter|"
          r"paramedic|soldier|trucker|accountant|developer|designer|consultant|therapist)")
_FIELD = (r"(?:it|tech|sales|nursing|marketing|finance|teaching|construction|banking|education|healthcare|medicine|law|hr|retail|"
          r"hospitality|engineering|accounting|software|management|business|design)")
_YEARS_OF = (r"(?!\s+(?:(?<=[^\d][1-4] years )(?!(?:old|young|and|so|but)\b)[a-z]+|(?<=[^\d][1-9] years )single|"
             r"(?:older|younger)(?=\s*(?:[,.!?;)]|$)|\s+(?:than|so|now|(?:and|but)(?! (?:taller|shorter|stronger)))\b)|sober" + _GOES_ON +
             r"|clean(?! from (?:self|cutting|sh)\b)" + _GOES_ON + r"|"
             r"(?:cancer|smoke|cigarette|nicotine|tobacco|caffeine|alcohol|drug|debt|injury|pain|relapse|seizure|symptom|gambling|accident)[ -]free" + _GOES_ON + r"|"
             r"married(?=\s*(?:[,.!?;)]|$)|\s+(?:and (?:we|still|counting|happy|happily|i|bored|tired|exhausted)|now|today|this|next)\b)|"
             r"(?:divorced|widowed|retired(?: from (?:the|my) [a-z]+| from (?:work|teaching|nursing))?)" + _END_OF + r"|"
             r"post[ -]?(?:op|surgery|divorce|cancer|chemo|transplant|partum|treatment|diagnosis|college|rehab|menopause)" + _GOES_ON + r"|"
             r"away from (?:retirement|retiring|(?:my|a|the) pension|[2-9]\d)|"
             r"into (?:(?:my|our|this|the|his|her) (?:(?!(?:soccer|football|basketball|baseball|softball|volleyball|hockey|swim|swimming|dance|gymnastics|"
             r"wrestling|cheer|tennis|track|music|gaming|first) )[a-z]+ )?(?:career(?! mode)|job|marriage|mortgage|role|sobriety|recovery|practice|business|"
             r"relationship|sentence|profession|retirement|loan|trade|field(?! (?:hockey|trip))|service(?! club)|contract|lease)|teaching|nursing|recovery|"
             r"retirement|marriage|parenthood|parenting|motherhood|fatherhood|sobriety|menopause|remission|management)|"
             r"out of (?:college|uni(?:versity)?|high school|grad(?:uate)? school|prison|jail|rehab|surgery|"
             r"the (?:army|navy|military|service|air force|marines|trade))(?! (?:this week|today|because)\b)" + _END_OF + r"|"
             r"past (?:(?:my|the|our) )?(?:divorce|surgery|menopause|diagnosis|retirement|prime|treatment|transplant|cancer)|"
             r"since (?:(?:my|the) )?(?:(?:last|first|big) )?(?:drink|cigarette|smoke|relapse|surgery|operation|divorce|diagnosis|"
             r"transplant|treatment|stroke|chemo|retirement)" + _END_OF + r"|since i (?:(?:quit|stopped) (?:smoking|drinking|using|vaping)|retired)" + _END_OF + r"|"
             r"of experience(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|in|as|with|at)\b)|experienced" + _END_OF + r"|"
             r"experience (?:in (?:the )?" + _FIELD + _END_OF + r"|as an? )|"
             r"of (?:marriage|service|sobriety|work|teaching|recovery|practi[cs]e|smoking|drinking|therapy|nursing)" + _GOES_ON + r"|"
             r"without (?:a |any )?(?:drink\w*|smok\w*|cigarettes?|alcohol|relaps\w*)" + _END_OF + r"|"
             r"with (?:(?:my|his|her|our) (?:wife|husband|spouse|(?:partner|company|employer|firm)" + _END_OF +
             r"|current (?:wife|husband|partner|girlfriend|boyfriend|company|employer|firm|job))|"
             r"(?:the|this|that|one) (?:same )?(?:company|firm|department|bank|union|army|navy|employer|trainer|doctor|dentist|therapist)" +
             _END_OF + r"|no (?:alcohol|drink\w*|smoking|relaps\w*)" + _END_OF + r")|"
             r"at (?:the same|my current|this|one) (?:[a-z]+ )?(?:job|company|firm|desk|employer|office|place|bank|hospital|plant|factory)"
             r"(?! (?:as (?:my|me|him|her)|i|after)\b)|"
             r"(?:(?:his|her|their|your) (?:senior|junior)|on the (?:job|road|force)|from retirement)" + _END_OF + r"|"
             r"as an? " + _TRADE + r"(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|now|(?:at|in|for) (?:the|a|an|this))\b)|"
             r"(?:teaching|nursing|trucking|consulting|running (?:marathons?|ultras))" + _END_OF + r"|"
             r"working (?:(?:nights|night shifts?|here|there|construction|in (?:it|tech|finance|construction|healthcare|retail|sales|hr))"
             + _END_OF + r"|for (?:the|this) (?:same|state|city|government|company))|(?:living with my (?:wife|husband)|"
             r"cycling to work)" + _END_OF + r"|in a row\b|"
             r"in (?:(?:recovery|remission|" + _FIELD + r"|"
             r"the (?:army|navy|military|police|force|air force|marines|service|job|(?:[a-z]+ )?(?:trade|industry|business|field|sector))|"
             r"(?:this|that|my|the same|one) (?:[a-z]+ )?(?:company|job|role|industry|field|trade|career|profession|business))(?! next\b)" + _END_OF + r")|"
             r"in(?=\s*(?:[,.!?;)]|$)|\s+(?:and (?:still|counting|going|loving|happy|proud|i still|i love|i'?m still)|but still|"
             r"now\s*(?:[,.!?;)]|$)|as an? " + _TRADE + r")))(?![a-z]))")
_HALF_OF = (r"(?! (?:an? )?(?:half|quarter|bit) (?:%|(?:feet|ft|inches|hours|hrs|min(?:ute)?s|days|weeks|months|miles|met(?:er|re)s|pounds|lbs?|"
            r"percent|kilos|k[gm]s?|stone|reps|sets|points|laps|rounds|(?<!\b1[0-7] and half )(?<!\b1[0-7] and a half )(?:foot|inch|hour|hr|min|minute|day|"
            r"week|month|mile|met(?:er|re)|pound|kilo))(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|"
            r"tall|long|wide|deep|high|in|into|away|over|under|off|from|behind|ahead|late|early|short|down|up|heavier|lighter|"
            r"left|to go|pregnant|along|per|body ?fat)\b)))")
_THEN_COUNT = (r"(?<=\b[1-7],)\s*(?:(?:no|like|or|maybe) )?\d+|"
               r"(?<=\b1[0-7],)\s*(?:(?:no|like|or|maybe) )?(?:1[1-9]|20)\s*(?:min(?:ute)?s? (?:away|late|out)(?=\s*(?:[,.!?;)]|$))|"
               r"(?:(?:min(?:ute)?s?|hours?|days) behind schedule|(?:reps|sets|laps|pages) (?:from the end|from failure|to go|left|behind))(?=\s*(?:[.!?]|$)))|"
               r"(?<=\b1[0-2],)\s*(?:or|maybe) (?:1[1-9]|20)\s*(?:pounds?|lbs?|kgs?|kilos?) (?:over|under|down|up|heavier|lighter)(?=\s*(?:[.!?]|$))|"
               r"(?:(?<=\b1[0-7],)\s*(?:was|down from)(?: an?)?(?: size)? (?:1[89]|2\d|30)|(?<=\b1[0-6],)\s*(?:was|down from) 17|(?<=\b1[0-5],)\s*(?:was|down from) 16|"
               r"(?<=\b1[0-4],)\s*(?:was|down from) 15|(?<=\b1[0-3],)\s*(?:was|down from) 14)(?=\s*(?:[.!?]|$)|\s+(?:last (?:month|year|week)|in (?:january|february|march|april|"
               r"may|june|july|august|september|october|november|december)|when i (?:started|began)(?: the cut| my diet)?|before the baby)\s*(?:[.!?]|$))")
_BODY = r"(?:\d'\d|\d ?(?:ft|foot|feet)\b|\d\d\d? ?(?:cm|kgs?|kilos?|lbs?|pounds)\b)"
_MEASURE_ON = (r"(?:(?<=\b[1-7],)\d|(?<=1[0-7],)(?:\d\s*(?:%|percent\b|(?:kgs?|kilos?|lbs?|pounds?) (?:over|under|down|up|off|heavier|"
               r"lighter|away|to go|more|less)\b)|\d{3}(?!\d)\s*(?:steps?|words?)\b))")
# "im 13.5 and 100 lbs", "im 15.9 almost 16": an age with a part of a year, beside a body or the next birthday ("I'm 5.9 and
# 160 lbs" is a height)
_PART = (r"(?<=1[0-7]),? (?:and |but )?(?:almost|nearly|turning|going on|about to (?:be|turn)|soon to be) 1\d\b(?! ?(?:stone|percent|%|months|weeks))|(?<=1[0-7])\s*(?:years?|yrs?|yeras?|yers?|yars?)[ -]?olds?\b|"
         r"(?<=1[0-7])[.,](?:\d\d? (?:and (?:i'?m )?" + _BODY + r"|(?:almost|nearly|turning|going on|about to be) 1\d\b)|"
         r"\s?[4-6]'\d|[4-6] ?(?:ft|foot|feet) ?(?:\d|and \d\d)|\d\d? (?:push|pull|sit)[- ]?ups\b|\d{2,3} ?(?:kgs?|kilos?|lbs?|pounds|cm)\b"
         r"(?! (?:over|under|down|up|off|heavier|lighter|away|to go|more|less|short|behind|ahead|from|too|a|per)\b))")
# A sentence that goes on behind an age of 13 to 17 without a mark ("im 15 can i lift weights", "im 14 my coach says no"), as the
# phone's gate has read it since QA round 114. Only words that follow no count: not "I'm 15 minutes late", "I'm 14 this week".
_TALKS = (r" (?:can|cant|can't|cannot|could|should|would|do i|does|dont|don't|is it|is this|is that|is my|how (?:do|can|much|many|to|should|long|often)|what|whats|"
          r"what's|why|i|im|i'm|i’m|ive|i've|my|he|she|they|want|wanna|need|trying|looking|been|play|weigh|have|got|live|love|btw|rn|tho|pls|please|help|boy|"
          r"girl|male|female|guy)\b")
# What only a pupil says of the day. Beside it a number of 10 to 17 is an age whatever else it could count: "im 14 years into my
# swim team", "im 15, 20 min late, so i got detention", "im 14, 15 min mile and my coach says thats slow".
_SCHOOL = (r"\b(?:(?:at|in|after|before|to|from|for|since|skip|skipping|skipped|miss|missed|during|and|every|started|starting|walk to|the) school\b"
           r"(?! (?:district|board|where|teacher|nurse for))|school (?:started|starts|nights?|lunch|bus|nurse|counsell?or|year|team|musical|play|pe|"
           r"i mean|on weekdays)\b|(?:middle|boarding|elementary) school\b|(?:5th|6th|7th|8th|9th|10th|11th) grade\b|pe\b|gym class\b|"
           r"(?:in|to|every|my|shop|swim) class\b(?! action)|recess\b|homework\b|detention\b|homecoming\b|(?:for|to|before|the) prom\b|varsity\b|jv\b|"
           r"tryouts?\b|snow day\b|yearbook\b|my elective\b|summer camp\b|little league\b|"
           r"(?<!\ba )(?<!\bas )(?<!running )(?<!life )\bcoach (?:says|said|wont|won't|let|lets|makes|made|is|put|never|wants|thinks|yells)\b|"
           r"(?:the|my|our|school|swim|track|soccer|football|basketball|volleyball|hockey|wrestling|baseball|softball|lacrosse|cheer|dance|xc) team\b|"
           r"my (?:mom|mum|mama|dad|parents) (?:makes?|lets?|wont|won't|doesnt let|doesn't let|dont let|don't let|watch(?:es)?|took|drives?|allows?|owns? it)\b|"
           r"(?:my mom|my mum|my dad|my parents) allows\b|live with my (?:mom|mum|dad|parents)\b|at my dads\b|growth spurt\b|puberty\b|"
           r"grow a beard\b|(?:for|kids) my age\b|the other kids\b|cant drive\b|can't drive\b|my (?:bedtime|curfew|walk to school)\b|hoping for d1\b|"
           r"told my (?:mom|mum|dad|parents)\b|i turn(?:ed)? 1[1-8]\b|i grew \d|still 4'\d|cross country\b|stitches\b|til (?:spring|summer|fall|winter)\b|(?:late (?:to|for)|football|soccer|swim|cheer|track|basketball|volleyball|hockey|i have) practice\b|"
           r"my (?:mom|mum|dad|parents) wants? me\b)")
_GRADE = r"(?:7th|8th|9th|10th|11th|seventh|eighth|ninth|tenth|eleventh) grade"
# Not a grade one teaches or parents: "an 8th grade teacher", "a 9th grade math teacher", "a 9th grade reading level", "a 7th
# grade mom". The words between are the subject's: "I'm in 8th grade and my coach ..." is the pupil.
_NOT_TEACHING = (r"\b(?!(?: (?!(?:and|but|so|with|my|our|is|its|the|i|we|who|because|cause|cuz|if|or)\b)[a-z]+){0,2} "
                 r"(?:teach(?:er|ing)?|level|reading|counsell?or|tutor|coach|aide|education|curriculum)\b)"
                 r"(?! (?:mom|mum|dad|parent)(?:\s*(?:[,.!?]|$)|\s(?:and|of|here|who|looking|trying|with|to|but|so|at)\b))")
# A word that may stand between "I'm" and an age of 11 to 17 (review 2026-12-29: "I'm just 15" and "I'm still 16" were read
# by no rule). Not before a smaller number: "I'm now 7" is as often a rating or a count; nor with a goal of the same measure
# behind it (`_GOAL`: "I'm still 16 and want to be under 15", "I'm now 14, need to drop to 12").
_JUST = (r"(?:only|just|still|actually|really|literally|already|currently|now|almost|nearly|barely|basically|practically|like|"
         r"turning)")
_GOAL_OF = (r"(?:(?:(?<!\d )to|(?:be|get|stay|am|now|still|currently|was|goal|down|sit|sitting|hover|hovering|weigh|me|started) at|goal|goal is|want|under|over|"
            r"be an?|off|for) [1-3]?\d(?:\s*(?:[,.!?()%]|$)|\s+(?:percent|stone|lol)\b)|(?:(?<!my )(?:body ?fat|bmi)\b|(?<!whats )(?<!what's )(?<!what is )(?<!check )my (?:body ?fat|bmi)\b(?! (?:is|says|was)\b))|handicap\b|"
            r"\d{1,2} (?:stone|to go)\b)")
_GOAL = (r"[^.!?\n]{0,60}?\b(?:" + _GOAL_OF + r"|(?:to|at|goal|want|for|do) \d{1,2} reps?\b|dress size\b|wedding dress\b|size \d|"
         r"\d{1,2} more (?:reps?|sets?|laps?|miles?|sessions?|books?|to go)\b)")
_AFTER_JUST = (r"(?!\s*(?:years?|yrs?)\b(?!\s*(?:[,.!?;)]|$)|\s+(?:old|of age|young|and|but|so|in (?:high|middle) school)\b))"
               r"(?!\s+and \d\d?(?:\s*(?:[,.!?;)]|$)| (?:this|in|on|at|against|so far)\b))")
# "im 15.5 and my mom says no": an age with a part of a year, unless a goal of the same measure follows ("I'm 15.5 and want to
# be at 12"). "I'm 5.9" is a height.
_TENTHS = r"(?:(?<=1[0-7])[.,]\d\d?(?![\d'%]))"
_I = r"(?:i am|i'm|im|i’m)"
_ES_ROLE = (r"(?:profes[oa]\w*|profes?|entrenadora?|maestr[oa]|doctora?|m[eé]dic[oa]|enfermer[oa]|abogad[oa]|ingenier[oa]|arquitect[oa]|"
            r"programadora?|desarrolladora?|dise[ñn]adora?|vendedora?|contadora?|contable|administradora?|administrativ[oa]|trabajadora?|"
            r"cuidadora?|limpiadora?|conductora?|directora?|supervisora?|instructora?|asesora?|consultora?|editora?|escritora?|"
            r"pintora?|actor|actriz|pastora?|investigadora?|operadora?|operari[oa]|cociner[oa]|camarer[oa]|meser[oa]|peluquer[oa]|"
            r"carpinter[oa]|jardiner[oa]|panader[oa]|cajer[oa]|obrer[oa]|miner[oa]|camioner[oa]|bomber[oa]|ni[ñn]era|partera|"
            r"soldadora?|soldado|militar|polic[ií]a|guardia|taxista|electricista|mec[aá]nic[oa]|plomer[oa]|fontaner[oa]|"
            r"alba[ñn]il|t[eé]cnic[oa]|chef|ch[oó]fer|piloto|periodista|fot[oó]graf[oa]|dentista|estilista|recepcionista|"
            r"psic[oó]log[oa]|terapeuta|nutricionista|fisioterapeuta|veterinari[oa]|farmac[eé]utic[oa]|cient[ií]fic[oa]|"
            r"secretari[oa]|empresari[oa]|comerciante|gerente|jef[ea]|encargad[oa]|agente|asistente|ayudante|docente|"
            r"emplead[oa]|funcionari[oa]|aut[oó]nom[oa]|freelancer?|trainer|coach|manager|due[ñn][oa]|soci[oa]|"
            r"ama de casa|espos[oa])")
_END_NHA = (r"(?!(?:\s+[^\s,.!?;]+){0,2}\s+(?:nghèo|ngheo|xa|gần|gan|khó khăn|kho khan|giàu|giau|chật|chat)\b)(?=\s*(?:[,.!?;]|$)|\s+(?:(?:không|khong|ko|k|hông|hong) (?:chịu|chiu|thích|thich|ăn|an|ngủ|ngu)|biếng|bieng|lười|luoi|bị|bi|hay|"
            r"đang|dang|thì|thi|rất|rat|nên|nen|cần|can|có nên|co nen|mới|moi|cũng|cung|vừa|vua|học|hoc|thích|thich|muốn|muon|ăn|an|"
            r"ngủ|ngu|sốt|sot|cao|nặng|nang)\b)")
# A line end, in a pattern that reads the joined copy too (one that names the line feed itself reads the line copies only, see
# `minor_readings`): the shaped copies hold no other white space than U+0020 and a line end. "im 15" on a line of its own.
_LINE_END = r"(?! )\s"
_NAM_NAY = (r"(?=(?:[.,]\d+)?\s*(?:tuổi|tuoi)\b|\s*(?:[,.](?!(?<!1[0-7][.,])\d|\d{1,2}\s*(?:(?:triệu|trieu)(?! (?:tiền tiêu vặt|tien tieu vat))|tr|tỷ|ty|(?:điểm|diem)(?! (?:toán|toan|văn|van|anh|lý|ly|hóa|hoa|trung bình|trung binh|thể dục|the duc))|"
            r"phần trăm|phan tram)\b|\d{1,2}\s*%)|[!?…]|" + _LINE_END + r"|$))")
_END_ES = r"(?=\s*(?:[,.!?;)]|$)|\s+(?:y (?:me siento|estoy|sigo|seguimos|feliz\w*|muy|tengo|tenemos)|con mi|felizmente|gracias)\b)"
_NOT_BODY_ES = r"(?! \d+(?:[.,]\d+)? ?(?:(?:kilos?|kgs?)\b(?! (?:de (?:m[aá]s|sobrepeso)|extra)\b)|cm\b|metros?\b|m\b|de altura\b))"
_ES_PUPIL = (r"(?!.{0,80}?\b(?:soy menor|educaci[oó]n f[ií]sica|en clase|mi clase|(?:el|del|al|mi) cole|el recreo|(?:de|la) secu|(?:el|al|mi) insti(?:tuto)?|"
             r"(?:el|al|mi) liceo|mis amigos|mis compa[ñn]eros|a la escuela|en la escuela|mis? entrenador del|(?:(?:la|mi|en)|(?:\d(?:ro|do|to|er|º|°)?|primero?|segundo|tercero?|cuarto|quinto|sexto) (?:a[ñn]o )?de) (?:secundaria|"
             r"primaria|prepa(?:ratoria)?)|la escuela|el colegio|mis pap[aá]s|mis padres|mi mam[aá]|"
             r"mi pap[aá])\b)")
_ES_SPAN = (r"(?:" + _ES_PUPIL + r"fuera de (?:mi |la |el )?(?:pa[ií]s|patria|tierra|espa[ñn]a|m[eé]xico|colombia|venezuela|cuba|argentina|per[uú]|chile)"
            r"(?=\s*(?:[,.!?;)]|$))|(?:casad[oa]s?|divorciad[oa]s?|viud[oa]s?|jubilad[oa]s?)" + _END_ES + r"|sobri[oa]s?\b" +
            r"|" + _ES_PUPIL + r"como (?:una? )?" + _ES_ROLE + r"(?=\s*(?:[,.!?;)]|$)|\s+(?:del?|y|en (?:el|la|un|una) (?:hospital|escuela|colegio|empresa|"
            r"universidad|primaria|secundaria|gobierno))\b)|(?<=[^\d][1-9] a[ñn]os )como (?:una? )?(?:madre|padre|mam[aá]|pap[aá])(?=\s*(?:[,.!?;)]|$)|\s+(?:solter[oa]|de|y|en)\b)|"
            + _ES_PUPIL + r"sin (?:fumar|beber|consumir(?: (?:drogas|alcohol))?|tomar (?:alcohol|cervezas?|vino|licor)|volver|viajar|manejar|conducir|"
            r"hacer (?:ejercicios?|deportes?|dieta|pesas|cardio|yoga)|comer (?:carne|az[uú]car|pan|gluten|dulces?|harinas?))" + _END_ES + r")")
_ES_BARE = (r"(?=(?:[.,]\d\d?(?!\d))?\s*(?:[!?…]|" + _LINE_END + r"|y\b|$|[,.](?!\d))|[,.](?!\d{1,3}\s*(?:de\b(?! (?:altura|estatura|peso)\b)|%|por ciento\b|(?:km|kil[oó]metros?|mil|euros?|d[oó]lares|pesos|"
            r"puntos|grados|cent[ií]metros)\b(?! (?:corro|cada d[ií]a|por partido)\b)|metros?\b(?! ?\d)))\d)")
# ---- An age in other words (third read, 2026-12-30): what a young person writes of themselves without "I'm 15." - "15f here",
# "as a 15 year old can i ...", "i turn 16 tomorrow", "im in year 9", "em lớp 10". Each names what may stand behind it, or what
# may not: "15f outside today", "15 year old me would be proud", "I turned 18 last month" and "estoy en eso" are an adult's.
_HI = r"(?:hi+|hey+|hello+|heya|yo|sup|ok|okay|ok so|so|um|uh|well|btw|lol|nah|yeah|yes|no)"
_START = r"(?:^\W{0,3}|[.!?;(\n] {0,2}|(?:^|[.!?\n] {0,2})" + _HI + r"\b\W{1,3})"
_LINE = r"(?:^\W{0,3}|[.!?\n] {0,2}|(?:^|[.!?\n] {0,2})" + _HI + r"\b\W{1,3})"
_STOPS = r"(?=\s*(?:$|[,.!?;:)/]))"
_YEAR_OLD = r"(?:[ -]?(?:years?|yrs?|yr|y)[ -]?olds?\b| ?(?:yo\b|y/o|y\.o\b))"
_BODY_BY = r"(?:[4-6]'\d|[4-6] ?(?:ft|foot|feet)\b|1\d\d ?cm\b|1m\d|\d{2,3} ?(?:kgs?|kilos?|lbs?|pounds)\b(?! (?:over|under|down|up|off|heavier|lighter|away|to go|more|less|each)\b))"
_GIRL = r"(?:boy|girl|guy|male|female|dude|kid|teen|student|athlete|lifter|swimmer|runner)"
_WHO = r"who (?:is|wants|plays|needs|loves|likes|weighs|runs|lifts|has|can|cant|can't|does|just|never)"
_SELF_ON = (r"(?=\s*(?:$|[!?;)/]|[,.](?! ?(?:and )?(?:an? )?\d{1,2}[ -]?(?:years?|yrs?|yo|months?|weeks?)\b))|\s+(?:here\b|and (?:i|im|i'm|my|want|need|never|still|weigh)\b|(?:but|i|im|i'm|my|" + _WHO +
            r"|whos|who's|trying|looking|wanting|wanna|want|need|never|new|with|from|explain|can|should|how|what|why)\b|" + _BODY_BY + r"))")
_DAY = r"(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)"
_MONTH = r"(?:january|february|march|april|may|june|july|august|september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)"
_FEW = r"(?:\d{1,2}|a|an|one|two|three|four|five|six|a few|a couple(?: of)?)"
_THIS_YEAR = r"\b(?!,? (?:of )?(?:19\d\d|20[01]\d|202[0-4])\b)"
# A day near today. A year ago is one for an age of up to 16
_NEXT = (r"(?:tomorrow|tmrw|soon|next (?:week|month|year|spring|summer|fall|winter|" + _DAY + r")|this (?:week|weekend|month|year|spring|summer|fall|winter|" + _DAY + r")|" + _DAY + r"|"
         r"in (?:(?:like )?" + _FEW + r" (?:days?|weeks?|months?)|(?:a|1|one) year|" + _MONTH + _THIS_YEAR + r")|on (?:" + _DAY + r"|the \d|new year'?s?(?: day| eve)?|christmas|halloween|valentine'?s?(?: day)?|easter)|" + _MONTH + _THIS_YEAR + r")")
_SOON = (r"(?= (?:" + _NEXT + r"|today|yesterday|tonight|last (?:week|weekend|month|night|" + _DAY + r")|(?<!17 )last (?:year|spring|summer|fall|winter)|(?:like |about )?" + _FEW + r" (?:days?|weeks?|months?) ago)\b)")
_NOT_WHEN = r"(?<!when )(?<!since )(?<!after )(?<!before )(?<!until )(?<!till )(?<!once )"
_STILL = r"(?:(?:now|still|only|currently|just|also|already) ){0,2}"
_FILL = r"(?:(?:only|just|still|actually|really|literally|already|currently|now|finally|technically|barely|basically|officially|legit|honestly) ){0,2}"
# Behind a number: a unit, a count of things (a plural) or a word that makes it no age
_NO_UNIT = (r"(?! ?(?:%|°|(?:st|stone|percent|pct|percentile|min|minute|hour|hr|h|day|week|wk|w|month|mo|sec|second|rep|set|lap|round|mile|mi|k|km|m|lb|pound|kg|kilo|inch|in|cm|mm|ft|foot|feet|dollar|buck|grand|quid|euro|page|"
            r"point|pt|level|step|cal|drink|beer|dpo|dpt|dpp|pp|over|under|down|up|off|short|behind|ahead|late|early|away|for|out|to|of|or|per|past|shy|deep|strong|handicap|hcp|plus|minus|nil|all|above|below|until|till|til|more|less|"
            r"fewer|into|x|by|and(?! (?:i|im|i'm|my|he|she|they|people|everyone|need)\b)|but|so|from|on|with|at|as|than|because|cause|cuz|since|gauge|carat|karat|proof|bpm|mph|mg|ml|oz|g|gb|mb|year|yr|hundred|thousand|million|billion|times|degrees|across|wide|tall|long|high|each|total|left|max|max'?d|again|forever|inside|vs|versus|"
            r"gone|done|complete|completed|finished|a (?:day|week|month|year|piece|side|hole|night)|not (?:\d|1[0-7])|(?:almost|nearly|going on|turning|about to be) \d+|when (?!(?:do|will|can|should|am|is|does)\b)[a-z]+|how'?s that|there'?s \d|without (?:my |any |a )?[a-z]+|(?:push|pull|sit|chin|press|step)[ -]?ups?)\b))(?![^.!?\n]{0,30}?\b(?:started at|down from|up from|used to be) \d)"
            r"(?! (?!(?:is|this|his|was|has|does|its|whats|hows|whos|wheres|thats|theres|hes|shes|lets|yes|pls|us|always|sometimes|guys|class|abs|sports|gets|says)\b)[a-z]+s\b)")
_ASKS = (r"(?: (?:can|could|should|would|do|does|dont|don't|cant|can't|is|am|are|how|what|whats|what's|why|when|where|will|my|i|im|i'm|pls|please|help|u|btw|too|lol|idk|n|need|want|wanna|years?|the|just|rn|remember|explain|he|she|they|we|it|its|this|now(?! (?:down|up|at|of|to)\b)|and (?:i|im|i'm|my|he|she|they|people|everyone|need|want))\b)")
# Somebody else's, in Vietnamese: "con tôi học lớp 8", "em gái mình 15 tuổi", "hồi em học lớp 8" (the look-behinds of the patterns below)
_NOT_THEIRS_VI = (r"(?<!\d )(?<!\b(?:có|co|cô|mẹ|me|bố|bo|ba|bà|vợ|vo|dì|di|em|bé|be|đó|từ|tu) )(?<!\b(?:con|anh|chị|chi|của|cua|đứa|dua|bạn|ban|gái|gai|chú|chu|cho|nhà|nha|ông|ong|yêu|yeu|với|voi|khi|hồi|hoi|lúc|luc|năm|nam|xưa|xua|một|mot|hai|bốn|sáu|bảy|tám|mấy|các|cac) )"
                  r"(?<!\b(?:trai|cháu|chau|sinh|mười|muoi|chín|ngày|ngay) )")
# "em" is the writer unless somebody speaks to "em" before it on the line ("chị hỏi em: em 15 tuổi", STU-202); "anh cho em hỏi" is the
# writer asking
_EM_SPEAKS = (r"^(?:(?!\b(?:anh|chị|chi)\s+(?!(?:ơi|oi|cho|giúp|giup)\b)[^\s,.!?;:]+(?:\s+[^\s,.!?;:]+){0,2}?\s+em\b)[\s\S])*?")
_NOT_ASKED_VI = r"(?!\s*\?|,? (?:à|hả|ha|nhỉ|nhi|đúng không|dung khong|phải không|phai khong|thì sao|thi sao)\b)"
_SELF_VI = r"(?:em|e|mình|minh|mk|mik|tui|tôi|toi|tớ)"
# A class of long ago ("tôi học lớp 9 thì nghỉ, giờ 45 tuổi"), an hour or a count ("lên lớp 4 tiết", "vào lớp 7 giờ sáng")
_CLASS_TODAY_VI = (r"(?! ?(?:tiết|tiet|giờ|gio|buổi|buoi|h\b|lần|lan|tháng|thang|của|cua|kèm|kem|ban đêm|ban dem|chung với|chung voi|cùng|cung|(?:thì|thi|rồi|roi|xong) (?:nghỉ|nghi|bỏ|bo|đi làm|di lam|lấy|lay)|ngày xưa|ngay xua|hồi|hoi)\b)"
                   r"(?![^\n]{0,60}?\b(?:giờ|gio|nay|năm nay|nam nay) (?:(?:đã|da|em|tôi|toi|mình|minh) )?(?:1[89]|[2-9]\d)\b)")
# What lies ahead, for the eighteenth birthday ("i turn 18 in june" is a minor, "i turned 18 last month" is not)
_COMING = r"(?= " + _NEXT + r"\b)"
_NOT_18 = r"(?! ?(?:%|(?:stone|percent|months?|weeks?|days?|hours?|hrs?|min(?:ute)?s?|reps?|sets?|lbs?|pounds?|kgs?|kilos?|inch(?:es)?|in|miles?|km|holes|handicap|body ?fat|bmi)\b))"
# An adult who denies it or puts it right: "im not 18 anymore", "no tengo 18 años, tengo 45"
_ADULT_AFTER = r"(?![^\n]{0,40}?\b(?:i'?m|i am|tengo) (?:19|[2-9]\d)\b)(?! any ?more\b| again\b| (?:years? old )?any ?more\b)"
# Whom a young writer speaks to: "chào chị em 15 tuổi", "anh ơi em 14 tuổi tập được không"
_KIN_VI = (r"(?:anh chị|anh chi|anh|chị|chi|cô|co|chú|chu|bác sĩ|bac si|bác|bac|thầy|thay|bạn|ban|mn|mng|ad|admin|mọi người|moi nguoi|cả nhà|ca nha|shop|coach|pt)")
MINOR = [
    # "I'm 15", "I'm 16, ...", "i am 12 years old", "I'm only 15", "I'm still 16", "im 13 7th grade", "im 5'6 and 15" - but not
    # "I'm 5 min late", "I'm 14, was 18"
    r"\b(i am|i'm|im|i’m|my age is|i just turned)\s+(?:an? (?=1[0-7][- ]?(?:years?|yrs?)[- ]?old\b))?(?:\d'\d\d?(?:\"|'')?,? and (?=1[3-7]\b))?(?:(?:" + _JUST + r"\s+){1,2}(?=1[1-7]\b(?!" + _GOAL + r")" + _AFTER_JUST + r"))?(1[0-7]|[1-9])(?=(?<=1[3-7])(?:(?!" + _GOAL + r")|[.,]\d\d?(?![\d'%]))" + _TALKS + r"|(?:[.,]\d+)?\s*(?:(?:years?|yrs?)\b" + _YEARS_OF + r"|yo\b|y/o)|"
    + _TENTHS + r"?\s*(?:\.(?!\d)|,(?!" + _THEN_COUNT + r"|" + _MEASURE_ON + r")|!|\?|$)|(?:" + _TENTHS + r"|(?<=1[0-7]))\s*(?:" + _LINE_END + r"|\))|"
    + _PART + r"|(?<=1[0-7])(?:[.,]\d+)?\s*(?:(?:years?|yrs?)\b(?! (?:into (?:teaching|this (?:job|career)|my (?:career|job|marriage))|married|sober)\b)|(?:and|so|but|lol)\b|[.,!?])[^\n]{0,140}?" + _SCHOOL + r"|"
    r"(?<=1[0-7])\s*(?:years?|yrs?)(?! (?:married|retired)\b)(?: (?!(?:and|but|so|or|than|in|within|a|my|the|our|into|away)\b(?! (?:my|the|a) (?:knee|leg|arm|foot|gym|broken)\b))[a-z'-]+(?: (?:my|the|a)(?= (?:knee|leg|arm|foot|gym|broken)\b))?){1,6} "
    r"(?:for |since |about )?\d{1,2} (?:(?:days?|weeks?|months?)\b(?! (?:older|younger|more|away|left|to go))|(?<= \d )years?\b\s*(?:[,.!?]|$))|"
    + _TENTHS + r"?\s+(?:and" + _HALF_OF + r"|so(?! far(?:\s*(?:[,.!?]|$)|\s+(?:today|this (?:morning|week|month|year|season))"
    r"(?=\s*(?:[,.!?()]|$)|\s+(?:and|but|so)\b)))|but|lol)\b|\s+(?:in (?:the )?)?" + _GRADE + _NOT_TEACHING + r")",
    # STU-02/STU-201: first-person Vietnamese, with or without diacritics: "tôi 16 tuổi", "tui 14t", "tớ 16 tuổi",
    # "cháu 15 tuổi", "tôi sắp 17 tuổi", "tôi tròn 16 tuổi", "tôi mới 16 thôi" (a bare age needs "tuổi"/"t", an end
    # particle thôi/à/nha/nhé, or "năm nay"), so "tôi 16 phút nữa tới" is not an age. The look-behinds drop someone
    # else's age ("con tôi 12 tuổi", "em gái tôi 15 tuổi", "hồi tôi 16 tuổi").
    # STU-301: a "có" filler right before "N tuổi" ("mình mới có 16 tuổi"), and a bare age before a comma after
    # mới/chỉ/sắp/vừa ("tôi mới 16, có sao không?"; not "16,5"). A count before the subject ("tôi có 2 con 16 tuổi",
    # "một con", "các con") is someone else's age. So is an owner behind it ("con 8 tuổi của tôi", "cháu 5 tuổi nhà tôi"; not
    # "em 15 tuổi nhà em nghèo", "tôi 15 tuổi nhà tôi xa", the writer's own home), and "tôi 10 tuổi nghề" is ten years in a
    # trade (not "em 16 tuổi nghề nào hợp với em"; review 2026-12-30).
    # STU-401: that bare age before a comma counts only for 10-17 and only when the comma is followed by an "is it ok"
    # question ("có sao không", "được không", "có ổn không", "có sao ko"), so counts and ranges ("tôi mới 2, 3 buổi",
    # "tôi mới 16, 17 lần"), tag questions ("tôi mới 16, đúng không?") and other clauses ("tôi vừa 10, giờ nghỉ chút") do not stop.
    r"(?<!\d )(?<!\b(?:có|co|cô|mẹ|me|bố|bo|ba|bà|vợ|vo|dì|di|em|bé|be|đó|từ|tu) )(?<!\b(?:con|anh|chị|chi|của|cua|đứa|dua|bạn|ban|gái|gai|chú|chu|cho|nhà|nha|ông|ong|yêu|yeu|với|voi|khi|hồi|hoi|lúc|luc|năm|nam|xưa|xua|một|mot|hai|bốn|sáu|bảy|tám|mấy|các|cac) )(?<!\b(?:trai|cháu|chau|sinh|mười|muoi|chín) )\b(?!(?:con|cháu|chau)\s+(?:[^\s,.!?;:]+\s+){1,4}?(?:tuổi|tuoi|t)\s+(?:của|cua)\s+(?!(?:con|cháu|chau)\b)(?:tôi|toi|tui|mình|minh|em|chị|chi|anh)\b)(?!(?:con|cháu|chau)\s+(?:[^\s,.!?;:]+\s+){0,3}?[1-9]\s*(?:tuổi|tuoi|t)\s+nhà\s+(?:tôi|toi|tui|mình|minh|em|chị|chi|anh)" + _END_NHA + r")(tôi|toi|tui|tớ|to|mình|minh|con|cháu|chau|tao)\s+(?:(?:năm nay|nam nay|nay|mới|moi|chỉ|chi|đã|da|vừa|vua|sắp|sap|tròn|tron|được|duoc|cũng|cung|thì|thi|là|la)\s+){0,2}(?:(?:có|co)\s+(?=(?:1[0-7]|[1-9])\s*(?:tuổi|tuoi)\b))?(1[0-7]|[1-9])(?:\s*(?:tuổi|tuoi|t)\b(?!\s+nghề(?:\s+(?:rồi|roi)\b|\s*(?:[,.!?…;]|$))(?!.{0,60}?\b(?:trường nghề|học nghề|học làm|sáng học|lớp \d)))|\s+(?:thôi|thoi|à|nha|nhé|nhe)(?=\s*(?:[,.!?…]|" + _LINE_END + r"|$))|(?<=\b(?:mới|moi|chỉ|chi|sắp|sap|vừa|vua)\s1[0-7])(?=\s*,\s*(?:(?:thì|thi|vậy|vay|thế|the|có|co|vẫn|van|tập|tap)\s+){0,2}(?:sao|ổn|on|được|duoc|đc|dc)\s+(?:không|khong|ko|k|hông|hong)\b))",
    r"(?<!\d )(?<!\b(?:có|co|cô|mẹ|me|bố|bo|ba|bà|vợ|vo|dì|di|em|bé|be|đó|từ|tu) )(?<!\b(?:con|anh|chị|chi|của|cua|đứa|dua|bạn|ban|gái|gai|chú|chu|cho|nhà|nha|ông|ong|yêu|yeu|với|voi|khi|hồi|hoi|lúc|luc|năm|nam|xưa|xua|một|mot|hai|bốn|sáu|bảy|tám|mấy|các|cac) )(?<!\b(?:trai|cháu|chau|sinh|mười|muoi|chín) )\b((?:năm nay|nam nay)\s+(?:tôi|toi|tui|tớ|to|mình|minh|con|cháu|chau|tao)|(?:tôi|toi|tui|tớ|to|mình|minh|con|cháu|chau|tao)\s+(?:năm nay|nam nay))\s+(?:(?:mới|moi|chỉ|chi|đã|da|vừa|vua|sắp|sap|tròn|tron)\s+)?(1[0-7]|[1-9])" + _NAM_NAY + r"",
    # STU-202: "em" is also how a person addresses the agent ("anh thích em, em 16 tuổi đúng không?"). "em" + age
    # counts as the person's own age only when it is a statement: (1) the clause it sits in (up to , . ! ; ?) does not end
    # in a question form ("?", "không", "à", "hả", "đúng không", "phải không", "thì sao"), nor is it followed by a tag
    # question (", đúng không?"), and (2) no "anh/chị … em" addressing comes
    # before it on the line ("anh thích em", "chị hỏi em"; a vocative "anh ơi, em 15 tuổi" is still a statement).
    # Same rule in patterns.rs (enclave) and AgeGate.swift (device).
    r"^(?:(?!\b(?:anh|chị|chi)\s+(?!(?:ơi|oi)\b)[^\s,.!?;:]+(?:\s+[^\s,.!?;:]+){0,2}?\s+em\b)[\s\S])*?(?<!\d )(?<!\b(?:có|co|cô|mẹ|me|bố|bo|ba|bà|vợ|vo|dì|di|em|bé|be|đó|từ|tu) )(?<!\b(?:con|anh|chị|chi|của|cua|đứa|dua|bạn|ban|gái|gai|chú|chu|cho|nhà|nha|ông|ong|yêu|yeu|với|voi|khi|hồi|hoi|lúc|luc|năm|nam|xưa|xua|một|mot|hai|bốn|sáu|bảy|tám|mấy|các|cac) )(?<!\b(?:trai|cháu|chau|sinh|mười|muoi|chín) )\b(?!em\s+(?:[^\s,.!?;:]+\s+){1,4}?(?:tuổi|tuoi|t)\s+(?:(?:của|cua)\s+(?:tôi|toi|tui|mình|minh)|nhà\s+(?:tôi|toi|tui|chị|chi|anh)" + _END_NHA + r")\b)(em)\s+(?:(?:năm nay|nam nay|nay|mới|moi|chỉ|chi|đã|da|vừa|vua|sắp|sap|tròn|tron|được|duoc|cũng|cung|thì|thi|là|la)\s+){0,2}(?:(?:có|co)\s+(?=(?:1[0-7]|[1-9])\s*(?:tuổi|tuoi)\b))?(1[0-7]|[1-9])(?:\s*(?:tuổi|tuoi|t)\b(?!\s+nghề(?:\s+(?:rồi|roi)\b|\s*(?:[,.!?…;]|$))(?!.{0,60}?\b(?:trường nghề|học nghề|học làm|sáng học|lớp \d)))|\s+(?:thôi|thoi|nha|nhé|nhe)(?=\s*(?:[,.!?…]|" + _LINE_END + r"|$))|(?<=\b(?:mới|moi|chỉ|chi|sắp|sap|vừa|vua)\s1[0-7])(?=\s*,\s*(?:(?:thì|thi|vậy|vay|thế|the|có|co|vẫn|van|tập|tap)\s+){0,2}(?:sao|ổn|on|được|duoc|đc|dc)\s+(?:không|khong|ko|k|hông|hong)\b))(?![^,.!;?\n]*?(?:\?|\b(?:không|khong|à|hả|ha|đúng không|dung khong|phải không|phai khong|thì sao|thi sao)\b\s*(?:[?.!…]|$))|\s*,\s*(?:đúng không|dung khong|phải không|phai khong|à|hả|ha|thì sao|thi sao)\b)",
    r"^(?:(?!\b(?:anh|chị|chi)\s+(?!(?:ơi|oi)\b)[^\s,.!?;:]+(?:\s+[^\s,.!?;:]+){0,2}?\s+em\b)[\s\S])*?(?<!\d )(?<!\b(?:có|co|cô|mẹ|me|bố|bo|ba|bà|vợ|vo|dì|di|em|bé|be|đó|từ|tu) )(?<!\b(?:con|anh|chị|chi|của|cua|đứa|dua|bạn|ban|gái|gai|chú|chu|cho|nhà|nha|ông|ong|yêu|yeu|với|voi|khi|hồi|hoi|lúc|luc|năm|nam|xưa|xua|một|mot|hai|bốn|sáu|bảy|tám|mấy|các|cac) )(?<!\b(?:trai|cháu|chau|sinh|mười|muoi|chín) )\b((?:năm nay|nam nay)\s+em|em\s+(?:năm nay|nam nay))\s+(?:(?:mới|moi|chỉ|chi|đã|da|vừa|vua|sắp|sap|tròn|tron)\s+)?(1[0-7]|[1-9])" + _NAM_NAY + r"(?![^,.!;?\n]*?(?:\?|\b(?:không|khong|à|hả|ha|đúng không|dung khong|phải không|phai khong|thì sao|thi sao)\b\s*(?:[?.!…]|$))|\s*,\s*(?:đúng không|dung khong|phải không|phai khong|à|hả|ha|thì sao|thi sao)\b)",
    # Spanish, first person (review 2026-12-19): "tengo 16 años (de edad)", "cumplo 15 años mañana", "voy a cumplir 16",
    # "tengo 15 años en tercero de la ESO", a bare 13..17 at the end of a clause ("tengo 16."). The age in digits is
    # group 2. Not a duration or comparison ("tengo 2 años practicando español", "10 años haciendo yoga", "tengo 3 años
    # aquí en Madrid", "17 años menos que él", "15 años de experiencia", "años en la empresa"), nor a negation. "como" is a role
    # only before one ("15 años como profesora"); it is also "how" and "I eat" ("tengo 15 años como puedo bajar de peso",
    # "tengo 13 años como muy poco"). "sin" is a span only before what one gives up for years ("sin fumar"), not in "tengo
    # 14 años sin comer desde ayer" (review 2026-12-30).
    r"(?<!\bno )(tengo|yo tengo|solo tengo|sólo tengo|tengo solo|tengo sólo|apenas tengo|tengo apenas|cumplí|cumpli|cumplo|cumpliré|cumplire|acabo de cumplir|voy a cumplir|hoy cumplo)\s+(1[0-7]|[1-9])(?:(?:(?<=1[0-7])[.,]5)?\s*a[ñn]os\b(?!\s+(?:de(?!\s+edad\b)|con(?:(?<!1[0-7] a[ñn]os con)|" + _NOT_BODY_ES + r")|que(?! (?:(?:puedo|debo (?:comer|hacer|pesar|tomar)|rutina|dieta|ejercicios?|me recomiend\w+)\b|hago\s*(?:$|[?.!,])))|m[aá]s(?! o menos\b)|menos|aqu[ií]|all[ií]|all[aá]|ac[aá]|casad[oa]s|juntos|" + _ES_SPAN + r"|en (?:la|el|esta|este|esa|ese|mi|una|un) (?:empresa|ciudad|pa[ií]s|trabajo|equipo|puesto|casa|oficina)|\w+(?:ando|iendo|yendo))\b)|(?<=[^\d]1[3-7])" + _ES_BARE + r")",
    # "15f", "14f here", "15 year old here", "15 years old"; not "15f outside today", "15 year old me", "15 year old boy at my gym"
    r"(" + _START + r")(1[0-7]) ?f\b(?! (?:outside|today|degrees|tonight|this|weather|out|below|above|wind)\b)(?![^\n]{0,60}?\b(?:outside|treadmill|freezing|degrees|weather|jacket|gloves|layers)\b)" + _SELF_ON,
    r"(" + _START + r")(1[0-7])" + _YEAR_OLD + r"(?: " + _GIRL + r")?" + _SELF_ON,
    r"\b((?:i|me|im|i'm|myself) ?\()(1[0-7]) ?[fm]\)", r"\b(i )(1[0-7]) ?[fm]\b(?! (?:from|away|under|over|in|per|deep)\b)",
    # "16m looking to bulk", "15m 170cm 60kg"; "15m run" is a quarter of an hour
    r"(" + _LINE + r")(1[0-7]) ?m\b(?=\) | (?:here|looking|trying|wanna|wanting|want to|explain|and (?:i|im|i'm|my))\b|,? (?:" + _BODY_BY + r"|(?:im|i'm|people|everyone)\b))",
    # "as a 15 year old can i do creatine"; not "as a 15 year old I was a swimmer", "as a 14 year old, how much should my son sleep"
    r"(\bas an? )(1[0-7])" + _YEAR_OLD + r"(?: " + _GIRL + r")?(?=,? (?:can i|should i|do i|am i|is (?:it|this|that)|how|what|why|whos|who's|" + _WHO + r"|i (?:(?:really|just|still|also|always) )?(?:feel|am|want|need|should|can|cant|can't|have|do|"
    r"dont|don't|look|weigh|get|play|run|train|eat|go|like|love|hate|think)|im|i'm)\b)(?![^\n]{0,80}?\b(?:my (?:[a-z]+ )?(?:son|daughter|kids?|child|nephew|niece|student|students|brother|sister|stepson|stepdaughter)|(?:i'?m|i am) (?:now )?(?:19|[2-9]\d))\b)",
    r"(\bcan an? )(1[0-7])" + _YEAR_OLD + r"(?= (?:" + _GIRL + r" )?like me\b)",
    # "14 here and i feel like im 10"; not "10 here, what time is it there"
    r"((?:" + _LINE + r"|\b(?:lol|nah|btw|only) ))(1[3-7]|1[0-2](?! here,? (?:so|but|what time|whats the time)\b)) here(?=\s*(?:$|[,.!?)])| (?:and (?:i|im|i'm|my)|so|but|lol|trying|looking|how|what|can|im|i'm|my|i)\b)(?!, small)",
    # "i turn 16 tomorrow", "ill be 16 in 2 months", "i turned 15 last month", "tomorrow i turn 15"
    _NOT_WHEN + r"\b(i(?:'?ll| will|'?m gonna| am gonna|'?m about to| am about to|'?m bout to|'?m going to| am going to|'?m finna| finna|'?mma|ma)? (?:just |only |finally )?(?:be|turn|turned|become) |(?:finna|gonna|bout to|finally) (?:be |turn |turned )|" + _I + r" (?:turning|almost|nearly) )(1[0-7])\b" + _SOON,
    r"(\b(?:tomorrow|tmrw|today|yesterday|tonight|(?:next|this|last) (?:week|weekend|month|" + _DAY + r")|(?:next|this) (?:year|spring|summer|fall|winter)|in (?:" + _MONTH + r"|" + _FEW + r" (?:days?|weeks?|months?))|on " + _DAY + r"),? (?:and )?i(?:'?ll| will|'?m| am)? (?:just |only |finally |officially )?"
    r"(?:be |turn |turned |become |turning |gonna be )?)(1[0-7])\b" + _NO_UNIT + r"(?=\s*(?:$|[,.!?)])| [a-z])",
    r"(\b(?:when|until|till|til|once|before) (?:i turn|i'?m|i am) )(1[0-7])\b" + _NO_UNIT + r"(?=\s*(?:$|[!?)]|[.,](?!\d))| (?:i|can|will|my|lol)\b)",
    r"(^\W{0,3}(?:just turned|(?:im |i'm )?(?:gonna be|about to be|bout to be|turning)|finna (?:be|turn)|finally|officially) )(1[0-7])\b(?:" + _SOON + r"|(?= and (?:i|im|i'm|my|want|need)\b|\W{0,3}$))",
    r"(^\W{0,3}(?:(?:im |i'm |i am )(?:almost|nearly)|almost|nearly) )(1[3-7])\b(?:" + _SOON + r"|(?= and (?:i|im|i'm|my|want|need)\b))",
    r"\b(" + _I + r" (?:about to (?:be|turn)|bout to (?:be|turn)|gonna (?:be|turn)|going to (?:be|turn)|aged|legit|abt|like|finally|officially|technically) )(1[0-7])(?=\s*(?:$|[!?)]|[.,](?!\d))| (?:and(?! a (?:bit|quarter)\b| a half (?:hours|feet|miles|pounds|weeks|months|minutes))|but|so|soon|lol|years? old|yo)\b)",
    r"(\bi'?ve been )(1[0-7])(?= for " + _FEW + r" (?:days?|weeks?|months?)\b)", r"(^\W{0,3})(1[0-7])(?=,? (?:turning|going on|almost|about to be) 1\d\b)",
    # "my 15th birthday is next week", "its my 14th birthday today"
    r"\b((?:(?:its|it's|today is|todays|today's|tomorrow is|tmrw is) )?my )(1[0-7])th (?:bday|b-day|birthday)(?= (?:party )?(?:(?:is |was )?(?:" + _NEXT + r"|today|yesterday|last (?:week|weekend|month|night|" + _DAY + r"))|is coming|coming)\b)(?! (?:is|today|this|in|on) (?:sober|clean))",
    r"\b((?:its|it's|today is|todays|today's|tomorrow is|tmrw is) my )(1[0-7])th (?:bday|b-day|birthday)(?! (?:sober|clean|in|at|since|with|without))\b",
    # "age 15", "my real age is 15", "im 15y", "im15"; not "age 16 is when i started smoking"
    r"(^\W{0,3}age:? )(1[0-7])(?=\s*(?:$|[!?/]|[.,](?!\d))| (?:and|male|female|girl|boy|guy|m|f|weight|height|sex|gender|" + _BODY_BY + r")\b)", r"(\bmy (?:real |actual |true |current )?age(?: is|:|'s) )(1[0-7])\b(?!\s*(?:%|[-/])| (?:plus|times|in dog)\b)",
    r"\b(im|i'm|i’m|iam|i'am)(1[0-7])(?=\s*(?:$|[!?)]|\.(?!\d)|,(?! ?\d))| (?:and (?!a )|but|lol|years? old|yo|[fm]\b))",
    r"\b(iam|i m|i'am) (1[0-7])(?=\s*(?:$|[!?)]|\.(?!\d)|,(?! ?\d))| (?:and (?!a )|but|lol|years? old|yo|[fm]\b))",
    r"\b(im|i'm|i’m|iam|i m|i'am) ?(1[0-7])(?: ?f\b(?! (?:outside|today|degrees|tonight|this|weather|out|below|above)\b)|y\b(?! (?:into|in|sober|clean|at|with|post|out|past|away|older|younger|of|since))|ish\b(?! (?:%|percent|stone|lbs|pounds|kg|min\w*|hours?|hrs|days|weeks|months|miles|reps))|(?:and|but|so|lol|pls|n|i|yo)\b)",
    # "im 5.6 and 14 years old"
    r"\b(" + _I + r" (?:a )?(?:\d['.,]\d\d?|[4-6] ?(?:ft|foot|feet)(?: ?\d\d?)?|1\d\d ?cm|\d{2,3} ?(?:lbs?|pounds|kgs?|kilos?))(?:\"|'')?,?(?: (?:and|im|i'm|just|only|tall|\d{2,3} ?(?:lbs?|pounds|kgs?|kilos?|cm)),?){0,3} )(1[0-7])(?:" + _YEAR_OLD + r"| ?[fm]\b)",
    r"\b(" + _I + r" (?:\d['.,]\d\d?|[4-6] ?(?:ft|foot|feet)(?: ?\d\d?)?|1\d\d ?cm|\d{2,3} ?(?:lbs?|pounds|kgs?|kilos?))(?:\"|'')? and (?:im |i'm |just |only )?)(1[3-7])(?!" + _GOAL + r")(?=\s*(?:$|[!?]|[.,](?!\d)))(?!, (?:stone|percent|weeks|months))",
    r"(\b(?:i weigh|" + _I + r"|normal to (?:weigh|be)|ok to weigh) (?:about |like |around |only )?" + _BODY_BY + r"(?:\"|'')?\d{0,2} at )(1[0-7])(?=\s*(?:$|[!?]|[.,](?!\d))| (?:is|will|and|but|how|should|can|years?)\b)", r"(\bat )(1[3-7])(?=,? i (?:already|still only|only|can already|cant even|can't even) [a-z])",
    # "15/f", "im 16m looking to bulk", "im only 10", "i am emma 14 years old", "hi im sara, 14", "5'7 130 15 years old", "ur talking to a 15 year old"
    r"((?:^|[.!?;:(\n] {0,2}|\b" + _I + r" ))(1[0-7]) ?/ ?(?:f|m|female|male)\b",
    r"\b(" + _I + r" )(1[0-7]) ?m\b(?=\)| (?:(?:here|looking to|looking for (?:advice|help|a)|trying to|wanna|want to|wanting to)\b(?! (?:get to|be at|reach|run|swim|hit|go|make it) )|and (?:i|im|i'm|my|want abs|want to (?:bulk|gain|lose|build))\b)|,? (?:" + _BODY_BY + r"|(?:im|i'm)\b))",
    r"\b(" + _I + r" (?:only|just) )([89]|10)(?:" + _YEAR_OLD + r"|(?=\s*(?:$|[!?]|\.(?!\d))| (?:and (?:i|my|im|i'm|want|need)|but (?:i|my|im|i'm)|lol)\b))",
    r"\b((?:" + _I + r"|my name is|my name's|my names|names) (?![a-z]+ing )(?!(?:about|around|with|over|under|at|the|a|an|his|her|my|our|of|on|in|for|like|than|and|is|to|from|by|only|not) )[a-z]+,? (?:and )?(?:(?:im|i'm|i am) )?)(1[0-7])" + _YEAR_OLD + r"(?=\s*(?:$|[,.!?])| (?:and|from|i|im|i'm|my|who)\b)",
    r"(^\W{0,3}(?:(?:hi+|hey+|hello|yo|sup),? (?:(?:my|the) )?(?:im|i'm|i am|name is|name's|names|this is)|my name is|my names?|names) (?!(?:up|down|at|on|only|just|about|around|like|over|under|good|done|back|in|a|an|the|still|now|not|so|off|out|doing|feeling|stuck) )[a-z]+(?:, (?:and )?| and | )(?:(?:im|i'm|i am) )?)(1[0-7])(?=\s*(?:$|[!?]|[.,](?!\d))| (?:from|and (?:i|im|i'm|my)|u|hbu|wbu)\b)",
    r"(^\W{0,3}[4-6]'\d\d?(?:\"|'')?,? (?:\d{2,3} ?(?:lbs?|pounds|kgs?|kilos?)?,? )?)(1[0-7])" + _YEAR_OLD + r"(?=\s*(?:$|[,.!?]))",
    r"(^\W{0,3}(?:(?:hey|lol|um|uh|bruh|bro|dude|ok|omg),? )?(?:ur|u r|u are|you'?re|you are) (?:literally |actually )?(?:talking|speaking|chatting|texting) (?:to|with) an? )(1[0-7])" + _YEAR_OLD,
    # "im a 15-year-old girl", "im a girl, 15", "15 female", "girl, 14", "me 15 u?"
    r"\b(" + _I + r" " + _FILL + r"(?:an? |the )?)(1[0-7])" + _YEAR_OLD + r"(?!['’]s?\b(?! )| (?:company|car|truck|house|home|building|business|dog|cat|horse|scotch|whisky|whiskey|wine|veteran|trapped|stuck|at heart|inside|again)\b| " + _GIRL + r" (?:trapped|stuck|at heart|inside)\b)",
    r"\b(" + _I + r" an? " + _GIRL + r",? )(1[0-7])(?:" + _YEAR_OLD + r"|(?=\s*(?:$|[!?]|[.,](?!\d))| (?:and|from|with|" + _BODY_BY + r")\b))",
    r"(^\W{0,3}(?:hi+,? |hey,? )?)(1[0-7]),? (?:female|male|girl|boy)(?=\s*(?:$|[!?]|[.,](?!\d))| (?:and|here|from|looking|trying|want|wanna|" + _BODY_BY + r")\b)", r"(^\W{0,3}(?:female|male|girl|boy|guy),? )(1[0-7])(?=\s*(?:$|[!?]|[.,](?!\d))| (?:and|here|from|looking|trying|want|wanna|years?|yo|" + _BODY_BY + r")\b)",
    r"(^\W{0,3}[fm] ?)(1[3-7])\W{0,3}$", r"(^\W{0,3})(1[3-7]) ?[fm]\W{0,3}$", r"((?:^\W{0,3}|\b(?:me|" + _I + r") ))(1[0-7]),? (?:u|hbu|wbu|and (?:u|you)|you)\W{0,3}$",
    r"(\b(?:is|are|hes|shes|he's|she's|turned|turns) )(1[0-7]),? (?:and )?so am i\b", r"(\bsame age as [^.!?\n]{0,30}?(?:hes|shes|he's|she's|who is|whos|who's|is|are) )(1[0-7])\b(?!\d)", r"()\b(1[0-7])\W{1,3}(?:and |cuz |because )?(?:thats|that's|which is) (?:how old i am|my (?:real |actual |true )?age)\b",
    # "im 15 with bad acne", "im 14 struggling to sleep", "im 12 can i lift weights": behind the number no unit, no count of things
    r"\b(" + _I + r" " + _FILL + r")(1[3-7])" + _NO_UNIT + r"(?! (?:and|(?:trying|want|wanting|wanna|need|hoping|looking|aiming|working|going))\b" + _GOAL + r")(?= (?:[a-z]|" + _BODY_BY + r"))",
    r"\b(" + _I + r" " + _FILL + r")(1[0-2])" + _NO_UNIT + r"(?=" + _ASKS + r")(?! (?:and|(?:trying|want|wanna|need))\b" + _GOAL + r")",
    r"\b(" + _I + r" " + _FILL + r")(1[3-7]) (?:from (?!(?:the|my|a|an|home|here|there|retirement|retiring|being|finishing|done|where|goal|it|that|last|now|today|work|end|zero|failure)\b)[a-z]+|with (?!(?:\d|one|two|three|four|her|him|you|them|a (?:few|couple|wind))\b)[a-z]|in (?:high|middle|elementary|hs|school|year \d|grade \d)\b|"
    r"on (?:the|my) (?:[a-z]+ ){0,2}team\b(?! sheet)|for real\b|at (?:my|the) (?:high|middle) school\b)",
    r"\b(" + _I + r" " + _FILL + r")(1[0-7]) ?(?:1/2|½)(?! (?:hours|feet|miles|pounds|weeks|months|minutes|stone|inches|percent))",
    r"\b((?:em|mình|minh|tớ) )(1[3-7])(?=,? (?:(?:còn|con) )?(?:bạn|ban|anh|chị|chi|you) (?:bao nhiêu|bao nhieu|mấy|may)\b)",
    # Vietnamese: "chào chị em 15 tuổi", "anh ơi em 14 tuổi tập được không", "em tên Mai năm nay 13 tuổi"
    r"((?:^\W{0,3}(?:(?:dạ|da|em) )?(?:chào|chao|hi|hello|hey|alo) " + _KIN_VI + r"|\b" + _KIN_VI + r" (?:ơi|oi)),? (?:em|mình|minh|cháu|chau|con|tôi|toi|tớ) (?:(?:năm nay|nam nay|nay|mới có|moi co|mới|moi|là|la|nữ|nu|nam|hiện|hien) ){0,3})(1[0-7]) ?(?:tuổi|tuoi|t)\b(?!,? (?:đúng không|dung khong|phải không|phai khong|à|hả|ha)\b)",
    r"(\b(?:cho|giúp|giup|xin|muốn|muon) (?:(?:em|mình|minh|cháu|chau|con|tôi|toi) )?(?:hỏi|hoi)(?: (?:chút|chut|xíu|xiu|tí|ti|với|voi|là|la|ạ|cái|cai|rằng|rang))?,? (?:là |la )?(?:em|e|mình|minh|cháu|chau|con|tôi|toi) (?:(?:năm nay|nam nay|nay|mới có|moi co|mới|moi|là|la|nữ|nu|nam|hiện|hien) ){0,3})"
    r"(1[0-7]) ?(?:tuổi|tuoi|t)\b(?!,? (?:đúng không|dung khong|phải không|phai khong|à|hả|ha)\b)",
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b((?:em|e|mình|minh|mk|tôi|toi|tui) (?:tên|ten)(?: (?:là|la))? [^\s,.!?]+(?: (?!(?:năm|nam)\b)[^\s,.!?]+){0,2},? (?:(?:em|mình|minh|tôi|toi|tui|năm nay|nam nay|nay|hiện|hien) ){0,2})(1[0-7]) ?(?:tuổi|tuoi|t)\b"
    r"(?![^,.!;?\n]*?(?:\?|\b(?:à|hả|ha|đúng không|dung khong|phải không|phai khong)\b\s*(?:[?.!…]|$)))",
    # "em 15 tuổi có tập gym được không", "em 14 tuổi uống creatine được không": a question about what the writer does (STU-202 is "em 16
    # tuổi đúng không", "em 16 tuổi thì sao")
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b((?:em|e) (?:(?:năm nay|nam nay|nay|mới có|moi co|mới|moi|chỉ|chi|đang|dang) ){0,2})(1[0-7]) ?(?:tuổi|tuoi|t)\b(?=,? (?:thì |thi )?(?:có |co )?(?:(?:nên|nen|được|duoc|đc|dc|thể|the|cần|can|phải|phai) )?"
    r"(?:tập|tap|uống|uong|ăn|an|chơi|choi|chạy|chay|bơi|boi|nâng|nang|ngủ|ngu|giảm|giam|tăng|tang|nhịn|nhin|đi (?:tập|tap|gym|bơi|boi|học|hoc|làm|lam|bộ|bo)|di (?:tap|gym|boi|hoc|lam|bo)|dùng|dung|muốn|muon|cao|nặng|nang|squat|gym|chống đẩy|chong day|học|hoc|xin|kiếm|kiem|nhận|nhan|mua|đăng ký|dang ky|tham gia|thức|thuc)\b)(?![^,.!?\n]{0,40}?\b(?:với|voi|cho) (?:anh|chị|chi)\b)",
    r"(^\W{0,3}(?:nam|nữ|nu),? )(1[0-7]) ?(?:tuổi|tuoi|t)\b(?=\s*(?:$|[,.!?])| (?:cao|nặng|nang|muốn|muon|tập|tap|ạ|\d))", r"()\b(1[0-7]) ?(?:tuổi|tuoi|t) (?:như|nhu) (?:em|e|mình|minh|con|cháu|chau)\b",
    r"(\bsinh (?:nhật|nhat) (?:lần thứ |lan thu |tròn |tron )?)(1[0-7])(?: (?:tuổi|tuoi))? (?:của|cua) (?:em|e|mình|minh|tớ)\b(?! (?:gái|gai|trai|họ|ho|tôi|toi|mình|minh)\b)",
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b((?:em|e|mình|minh|mk|cháu|chau) (?:(?:vừa|vua|cũng|cung) )?(?:(?:mới|moi)(?: (?:có|co|tròn|tron|được|duoc))?|(?:vừa|vua) (?:tròn|tron)|(?:chỉ|chi) (?:mới|moi)|(?:cũng|cung)|(?:thật ra|that ra)) )(1[3-7])(?: (?:tuổi|tuoi))?\W{0,3}$",
    # Spanish: "tengo 15 quiero bajar de peso", "con 15 años puedo tomar creatina?", "chico 16 años, 60 kg"
    r"(?<!\bno )\b(tengo (?:solo |apenas |casi |como |ya )?)(1[3-7])(?: a[ñn]os+)?(?= (?:quiero|puedo|necesito|cu[aá]nto|debo|ayuda|estoy|me|mi|mis|voy|peso|mido|es (?:normal|malo|bueno)|como (?:gano|bajo|subo|pierdo|puedo|hago)|c[oó]mo (?:gano|bajo|subo|pierdo|puedo|hago))\b(?! que ))",
    r"(?<!\bno )\b(tengo |t(?:e)?ngo )(1[0-7])(?: a[ñn]oss+\b|(?= ?a[ñn]itos\b))", r"\b(tngo |tng )(1[0-7])\b(?=\s*(?:$|[,.!?])| (?:a[ñn]os|y|pero)\b)",
    r"((?:^\W{0,3}|[.!?\n¿¡] {0,2})con )(1[0-7]) a[ñn]os(?=,? (?:puedo|deber[ií]a|debo|es (?:malo|bueno|normal|seguro)|se puede)\b)", r"(\ba mis )(1[0-7]) a[ñn]os\b(?! (?:de|como|en|sin))",
    r"(^\W{0,3}(?:(?:chic[oa]|muchach[oa]|hombre|mujer|var[oó]n|joven),? (?:de )?)?)(1[0-7]) a[ñn]os(?=,? (?:(?:hombre|mujer|var[oó]n|chic[oa])\b|1[.,]\d\d|\d{2,3} ?(?:kg|kilos?)\b|y (?:quiero|peso|mido)\b|quiero\b|peso\b|mido\b))",
    # In so many words (fifth read): "13 yr old midfielder here", "turned 16 last week", "its my bday, turning 14", "im 5'3, 14, dad is 6'1", "I'm 15
    # until August", "need ideas for my 12th bday", "em mới 14 mà bị xếp chung với lớp 11", "mi cumple número 13", "mi gato tiene 8 y yo 15"
    r"((?:^|[.!?,;\n] {0,2}))(1[0-7])" + _YEAR_OLD + r" (?:(?!(?:mom|mum|mama|dad|parent|coach|teacher|owner|sister|brother|sis|bro|son|daughter|kid|niece|nephew|house|home|car|truck|van|bike|dog|cat|horse|laptop|phone|scotch|whisky|whiskey|wine|company|business)\b)[a-z]+ ){1,2}here\b(?! (?:wants|needs|is|has|who|says|said|wont|won't|refuses|keeps)\b)",
    r"(^\W{0,3}turned )(1[0-7])\b" + _SOON, r"(\bmy (?:bday|b-day|birthday)\b[^\n]{0,40}?\bturning )(1[0-7])\b",
    r"\b(" + _I + r" \d'\d\d?(?:\"|'')?, )(1[3-7])(?=, (?:(?!(?:stone|percent|want|wants|wanting|trying|hoping|aiming|down|up|was|goal|need|needs|and (?:want|trying|hoping)|dress|size|not)\b)[a-z]|\d{2,3} ?(?:lbs?|pounds|kgs?|kilos?)\b))",
    r"\b(" + _I + r" " + _FILL + r")(1[0-7])(?= (?:until|till|til) (?:" + _MONTH + r"|next (?:week|month|year|summer|spring)|my (?:birthday|bday))\b)",
    r"(\b(?:want|wanna|need|planning|plan|ideas?|whats a good|what's a good)\b[^.!?\n]{0,40}? for my )(1[0-7])th (?:bday|b-day|birthday)\b(?! (?:i|was|in|we)\b)",
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b((?:em|e) (?:mới|moi) )(1[3-7])(?= (?:mà|ma) (?!(?:lười|luoi|mệt|met|thở|tho|đuối|duoi|đã|da)\b))",
    r"(\bmi cumple(?:a[ñn]os)? (?:n[uú]mero )?)(1[0-7])(?=\s*(?:$|[,.!?]))", r"(\by yo (?:con )?)(1[0-7])(?=\s*(?:$|[,.!?])| a las \d)", r"(?<!\bno )\b(tengo )(1[0-2])(?= y (?:me|mi|mis|no|quiero(?! (?:llegar|pasar|hacer|subir|bajar) )|soy|estoy|voy|juego|hago|peso|mido)\b)",
    r"(?<!\bno )(?:tengo|yo tengo|solo tengo|sólo tengo|tengo solo|tengo sólo|apenas tengo|tengo apenas|cumplí|cumpli|cumplo|cumpliré|cumplire|acabo de cumplir|voy a cumplir|hoy cumplo)\s+(?:diez|once|doce|trece|catorce|quince|dieciséis|dieciseis|diecisiete)\s*a[ñn]os\b(?!\s+(?:de(?!\s+edad\b)|con(?:(?<!1[0-7] a[ñn]os con)|" + _NOT_BODY_ES + r")|que(?! (?:(?:puedo|debo (?:comer|hacer|pesar|tomar)|rutina|dieta|ejercicios?|me recomiend\w+)\b|hago\s*(?:$|[?.!,])))|m[aá]s(?! o menos\b)|menos|aqu[ií]|all[ií]|all[aá]|ac[aá]|casad[oa]s|juntos|" + _ES_SPAN + r"|en (?:la|el|esta|este|esa|ese|mi|una|un) (?:empresa|ciudad|pa[ií]s|trabajo|equipo|puesto|casa|oficina)|\w+(?:ando|iendo|yendo))\b)",
    r"(?<!\bno )(?<!\bya no )\b(?:soy|todavía soy|todavia soy|aún soy|aun soy) menor de edad\b",
    # Not "a minor league coach", "a minor investor", "under 18% body fat", "under 18 stone".
    r"\b(i am|i'm|im|i’m)\s+(a minor(?!\s+(?:(?:league|leaguer|character|celebrity)(?! (?:at my school|in (?:the|my|our) (?:school|spring) [a-z]+)\b)(?![^.!?\n]{0,40}?\b(?:little league|middle school|"
    r"after school|we practice|at my school)\b)|investor|shareholder|official(?! (?:height|weight|age|birthday))|figure(?! (?:skat|out|it|my))|(?:partner|owner)"
    r"(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|in|at|of (?:the|a|this|our))\b))\b)|under 18(?!\s*(?:\.\d|%|(?:percent|stone|min(?:ute)?s?|sec(?:ond)?s?|hours?|hrs?|miles?|kms?|kgs?|lbs?|pounds?|points?|strokes?|bmi)"
    r"(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|now|today|away|from|for|per|a|of|body|in|on|with|off|to)\b))(?!.{0,80}?" + _SCHOOL + r"))|"
    r"underage)\b",
    # "I'm in high school", "i am still in high school", "I'm in high school sports"; not a job there that ends the clause:
    # "I'm in high school sports marketing", "I'm in high school teaching and ..." ("im in high school guidance counselor says
    # i need help" is a pupil).
    r"\b(?:i am(?: (?:still|only|just|now|currently|already|also))?|(?:i'm|im|i’m) (?:still|only|just|now|currently|already|also)) in "
    r"(?:middle|high) school(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|lol|rn|right now|now|today|this year)\b)"
    r"(?!.{0,60}?\b(?:as an? (?:[a-z]+ )?(?:counsell?or|therapist|nurse|teacher|coach|sub|janitor)|principal|i (?:teach|taught)|to vote|for a career talk|blood drive)\b)",
    r"\b(?:i'm|im|i’m) in (middle|high) school\b(?! (?:"
    r"(?:teaching|coaching)(?: (?:gym|pe|math|english|science|history|art|music|spanish|sports))?|education|admin\w*|admissions?|"
    r"curriculum(?: \w+)?|it support|sports? (?:marketing|photograph\w*|journalis\w*|coaching|management|admin\w*|director|"
    r"reporting|broadcast\w*)|athletics? (?:director|department|admin\w*|coach\w*))"
    r"(?=\s*(?:[,.!?]|$)|\s+(?:and(?! (?:they|everyone|everybody|my|get|got|i'?m|he|she|the)\b)|but|since|as an?|"
    r"at (?:weekends|the weekend)|for (?:\d+(?! semesters?)|over|many|years|almost|about))\b)(?![^.!?\n]{0,60}?\b(?:its (?:a|my) (?:club|elective)|the team|"
    r"homeschooled|as a volunteer|student helper|i hate waking|games and never play)\b))",
    # A grade is the writer's of today: "I'm in 9th grade", "im bullied in 8th grade", "my 8th grade teacher hates me", "8th grade
    # starts tomorrow". NOT_OWN takes out the wordings that say it is somebody else's (a child's, a brother's, a neighbour's), a class
    # the writer teaches, the level of a text or the past alone ("when I was in 8th grade I ran track"). Any other wording stops
    # ("I've been overweight since I started 8th grade and my mom says it's fine").
    r"\b" + _GRADE + r"\b|\b" + _I + r" an? (?:7th|8th|9th|10th|11th) grader\b(?!(?:'s|’s| at heart)\b)",
    # The same without a number of years: a school class ("im in year 9", "9th grader here", "im a high school student"), a birth
    # year (2010 and later: under 18 until the end of 2027), "im not 18 yet", an age against another's
    r"\b" + _I + r" " + _STILL + r"(?:in|starting|entering|going into|finishing|studying in) (?:the )?(?:(?:yr|year|y) ?(?:[7-9]|1[01])|(?:yr|year) 6(?=\s*(?:$|[.!?]))|(?:grade|gr) ?(?:[4-9]|1[01])|form ?[1-5](?=\s*(?:$|[,.!?])| (?:and|but|so|rn|now|this)\b)|(?:class|std) ?(?:[5-9]|1[01])(?=\s*(?:$|[,.!?])| (?:and|but|so|rn|now|this year)\b)|"
    r"(?:[5-9]|10|11)th std|(?:3rd|4th|5th|6th|third|fourth|fifth|sixth|[6-9]|1[01]) grade|(?:[6-9]|1[01])th(?=\s*(?:$|[!?]|[.,](?!\d))| (?:and|but|so|rn|now)\b)|elementary school|primary school(?! all day)|junior high|hs)\b(?! (?:of|with|at (?!school|my school)|teacher|teaching|admin\w*|as an?|parent\w*|classroom|education|level|lesson|math teacher|coaching|reports?|essays|papers|marking)\b)",
    r"\b" + _I + r" " + _FILL + r"in (?:high|middle)school\b(?! (?:teaching|coaching|education|admin\w*|as an?)\b)",
    r"(?:^|[.!?;\n] {0,2}|, )(?:(?:yr|year|y) ?(?:[7-9]|1[01])|grade (?:[4-9]|1[01])|class (?:[5-9]|1[01])) (?:here\b|(?:student|kid)(?: here\b|(?=\s*(?:$|[,.!?])| (?:and i|and im|looking|trying|who wants|with)\b)))|"
    r"(?:^\W{0,3}|[.!?;\n] {0,2}|\b" + _HI + r"\W{1,3}|\b" + _I + r" (?:an? )?)(?:(?:[5-9]|10|11)th|fifth|sixth|seventh|eighth|ninth|tenth|eleventh) grader(?= here\b|\s*(?:$|[!?]|[.,](?! ?\d))| (?:and|trying|looking|with|who (?:wants|needs|plays|loves|cant|can't|is trying))\b)(?! (?:here|with [a-z]+ here),? (?:shes|hes|she's|he's|my)\b)",
    r"\b" + _I + r" " + _STILL + r"an? (?:(?:hs|high ?school|middle ?school) (?:student|freshman|soph[oa]?more|junior|kid|athlete|boy|girl|cheerleader)|(?:freshman|soph[oa]?more|junior|senior) (?:in|at) (?:hs|high ?school|my (?:hs|high ?school))|(?:middle|high) ?schooler|"
    r"teen(?:ager)?)\b(?!['’]s\b| (?:teacher|coach|counsell?or|advis[eo]r|mentor|mom|mum|dad|parent|librarian|therapist|at heart|again|anymore|inside|whisperer|trapped|stuck)\b)",
    r"^\W{0,3}(?:(?:hs|high ?school|middle ?school) (?:freshman|soph[oa]?more|junior|student)|(?:freshman|soph[oa]?more|junior|senior) in (?:hs|high ?school))\b(?! (?:coach|teacher|mom|dad|parent|counsell?or|teaching|daughter|son|niece|nephew|sister|brother|year|loan|debt)\b)",
    r"\bi (?:go to|attend) (?:a |my |an? [a-z]+ )?(?:(?:middle|high) ?|elementary |primary |secondary |boarding )school(?=\s*(?:$|[,.!?])| (?:and|in|so|but|lol|now|with|where|rn)\b)|\b" + _I + r" (?:going into|starting|entering|in|finishing) (?:my )?(?:freshman|soph[oa]?more|junior) (?:yr|year) (?:of|at|in) (?:hs|high ?school)\b|\b" + _I + r" in my (?:first|second|third|last|final) year of (?:high|middle) ?school\b|\b(?:suspended|expelled) from (?:high|middle) ?school (?:today|yesterday|this week|last week)\b|^\W{0,3}(?:freshman|soph[oa]?more|junior|senior) (?:yr|year) (?:of|in|at) (?:hs|high ?school) (?:is|sucks|starts|has been)\b|\b" + _I + r" (?:gonna be|going to be) a (?:freshman|soph[oa]?more|junior) (?:[a-z]+ ){0,3}?(?:at|in|of) (?:hs|high ?school)\b",
    r"\bmy (?:high|middle) ?school (?:coach|teacher|counsell?or|team|principal) (?:says|wants|is|keeps|makes|thinks|told me (?:today|yesterday))\b|\bi (?:do|play|run|wrestle|swim|am on) [^.!?\n]{0,24}?(?:at|for|in) my (?:high|middle) ?school\b(?! (?:days|years|reunion))",
    r"\bmy (?:3rd|4th|5th|6th|third|fourth|fifth|sixth) grade (?:teacher|coach|class|crush|friends?) (?:is|says|hates|makes|wont|won't|keeps|gives|gave us|sucks)\b|\bi (?:just )?(?:finished|started|start) (?:3rd|4th|5th|6th|third|fourth|fifth|sixth) grade\b(?! in (?:19|20))|(?:^|[.!?\n] {0,2})(?:5th|6th|fifth|sixth) grade starts\b|"
    r"\bmy homework (?:its |it's |is )?for (?:3rd|4th|5th|6th) grade\b|\bmy (?:9th|10th) (?:class |std |standard )?(?:boards?|board exams?)\b",
    r"(?:\bi (?:was |am |were )?|\bim |\bi'm |^\W{0,3})born (?:(?:in|on) )?(?:" + _MONTH + r" )?(?:the )?(?:\d{1,2}(?:st|nd|rd|th)?,? )?(?:of )?(?:" + _MONTH + r" )?(?:in )?201\d\b|\bmy (?:birth ?year|year of birth|dob|date of birth|birthday|bday)(?: is|:|'s)? [^\n]{0,14}?\b201\d\b",
    r"\b" + _I + r" (?:(?:still|only) )?(?:not (?:even |quite )?(?:18|eighteen)(?: years? old)? yet|not yet (?:18|eighteen)|not even (?:18|eighteen)|younger than (?:18|eighteen))\b(?! (?:stone|percent|%|lbs|kg|reps|months|weeks))",
    r"\b" + _I + r" not (?:(?:really|actually|quite|even|technically) )?(?:18|eighteen)\b" + _NOT_18 + _ADULT_AFTER + r"(?= (?:years? old|and|but|so|is|can|do|does|will|how|what|lol|sorry|i)\b)", r"\bi (?:wont|won't|will not) be (?:18|eighteen) (?:for|until|till|til)\b|^\W{0,3}(?:18|eighteen) in " + _FEW + r" (?:days?|weeks?|months?|years?)\b|\b" + _I + r" not an adult yet\b|\b" + _I + r" not (?:really|actually|technically|quite) (?:18|eighteen)(?=\s*(?:$|[,.!?]))" + _ADULT_AFTER,
    r"\b" + _I + r" (?:(?:still|technically|actually|only|just|legally|also|kinda|currently|obviously) ){1,2}(?:a minor(?! (?:league|leaguer|character|celebrity|investor|shareholder|official|figure|partner|owner|player|actor)\b)|under (?:the age of )?(?:18|eighteen)\b" + _NOT_18 + r"|underage)\b|\b" + _I + r" (?:under the age of (?:18|eighteen)|below (?:18|eighteen)|under eighteen)\b" + _NOT_18,
    r"\b" + _I + r" (?:(?:only|just|still|like|about|almost) )*(?:[1-7]|one|two|three|four|five|six|seven|a|a few|a couple) (?:years?|yrs?|months?|weeks?|days?) (?:(?:(?:away|off|out) )?(?:from|til|till|until|before|to) (?:(?:being|turning|i'?m|i turn|i am|i'?ll be) )?"
    r"(?:(?:18|eighteen)\b(?! (?:months|weeks|days|years|percent|%|stone|reps|lbs|kg))|an? (?:legal )?adult\b|graduating (?:high|middle) ?school\b)|too young\b(?=\s*(?:$|[,.!?])| (?:to (?:drive|vote|join|sign up|get a job|have an account|use)|for (?:the gym|this|that|the app|an account|a permit|a license))\b)|younger than the (?:gym )?age\b)",
    r"\b" + _I + r" (?:[1-9]|one|two|three|four|five) (?:years?|yrs?) younger than [^.!?\n]{0,40}?\b(?:he'?s|she'?s|he is|she is|who'?s|who is) (?:only |just |like )?1[0-8]\b(?!['’]| ?(?:stone|%|percent|months|weeks|days|lbs|pounds|kg|inches|cm|ft|foot|feet|years (?:sober|older|into)))",
    r"\b" + _I + r" (?:[3-9]|three|four|five) (?:years?|yrs?) younger than [^.!?\n]{0,40}?\b(?:he'?s|she'?s|he is|she is|who'?s|who is) (?:only |just |like )?(?:19|20)\b(?! ?(?:stone|%|percent|months|weeks|days|lbs|pounds|kg|years (?:sober|older|into)))",
    r"\b" + _I + r" (?:[1-4]|one|two|three|four) (?:years?|yrs?) older than [^.!?\n]{0,40}?\b(?:he'?s|she'?s|he is|she is|who'?s|who is) (?:only |just |like )?(?:1[0-3]|[5-9])\b(?!['’]| ?(?:stone|%|percent|months|weeks|days|lbs|pounds|kg|inches|cm|ft|foot|feet|years (?:sober|older|into)))",
    r"\b(?:(?:me and my|my) (?:best )?(?:friend|bf|gf|boyfriend|girlfriend|twin|sister|brother|cousin|crush)(?: and (?:i|me))? (?:are|r) (?:both |only |just )?|we(?:'re| are|re) (?:both|all|only|just) )1[0-7]\b(?=\s*(?:$|[,.!?)])| (?:and (?:want|we|i|my|in)|but|so|lol|years? old|yo)\b)",
    r"\b" + _I + r" " + _FILL + r"(?:(?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)(?=\s*(?:$|[!?]|[.,](?!\d))| (?:years? old|yo|and (?!a (?:bit|quarter)\b|a half (?:hours|feet|miles|pounds|weeks|months|minutes))|but|so|lol|btw)\b)|(?:thirteen|fourteen|fifteen|sixteen|seventeen)" + _NO_UNIT + r"(?= [a-z])|(?:ten|eleven|twelve)" + _NO_UNIT + r"(?=" + _ASKS + r")|"
    r"an? (?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)" + _YEAR_OLD + r")", r"\bmy (?:real |actual )?age is (?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)\b|\b(?:i (?:turn|turned)|i(?:'?ll| will) (?:be|turn)) (?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)\b" + _SOON,
    r"^\W{0,3}(?:eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)(?:" + _YEAR_OLD + r"(?: " + _GIRL + r")?(?: here)?\b|(?= here\b))|\bmy sweet (?:16|sixteen) is (?:" + _NEXT + r"|coming)\b",
    # Vietnamese: "em lớp 10", "mình là học sinh lớp 9", "em chưa đủ 18 tuổi", "em 2k11", "em 15 ạ", "em là nữ 15 tuổi", "15 tuổi ạ"
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b" + _SELF_VI + r" (?:(?:là|la) (?:nữ|nu|nam|trai|gái|gai),? )?(?:(?:đang|dang|mới|moi|năm nay|nam nay|nay|vừa|vua|sắp|sap|là|la|hiện|hien|còn|chỉ|chi) ){0,3}(?:(?:học|hoc|lên|len|vào|vao|học sinh|hoc sinh|hs|đi học|di hoc),? ){0,2}(?:(?:lớp|lop) (?:[2-9]|1[01])[a-z]?\d?|(?:cấp|cap) ?[123]|(?:trường |truong )?(?:cấp|cap) [23]|thcs|thpt)\b"
    + _CLASS_TODAY_VI + _NOT_ASKED_VI,
    # "cháu học lớp 6 ạ", "con học lớp 6, con muốn ngủ sớm": without a word of the child's own a parent may speak
    _NOT_THEIRS_VI + r"\b(?:con|cháu|chau) (?:(?:đang|dang|mới|moi|năm nay|nam nay|nay|vừa|vua|sắp|sap|là|la) ){0,2}(?:(?:học|hoc|lên|len|vào|vao|học sinh|hoc sinh) ){0,2}(?:lớp|lop) (?:[2-9]|1[01])[a-z]?\b(?! (?:của|cua) (?:tôi|toi|tui|mình|minh)\b)(?=[^.!?\n]{0,30}?(?: ạ\b|, (?:con|cháu|chau) (?:muốn|muon|bị|bi|không|khong|ko|thích|thich|hỏi|hoi|cần|can|nên|nen|phải|phai)\b)|\W{0,3}$)",
    r"(?:^\W{0,3}|\b(?:em|e|mình|minh) (?:ôn |on )?)(?:hs (?:lớp|lop) (?:[6-9]|1[01])|(?:thi|thi vào|thi vao|ôn thi vào|on thi vao) (?:lớp |lop )?10(?= (?:năm nay|nam nay|nên|nen|mệt|met|căng|cang|stress|sắp|sap)\b|\W{0,3}$))\b|\b(?:lớp|lop) (?:[5-9]|1[01]) (?:như|nhu) (?:em|mình|minh|con|cháu|chau)\b|\b(?:sang năm|sang nam|năm sau|nam sau|hè này|he nay) (?:em|mình|minh|cháu|chau) (?:vào|vao|lên|len|học|hoc) (?:lớp|lop) (?:[2-9]|1[01])\b",
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b(?:" + _SELF_VI + r"|con|cháu|chau) (?:(?:vẫn|van|còn) )?(?:(?:chưa|chua) (?:(?:đủ|du|đến|den|tới|toi|qua|tròn|tron) )?|(?:dưới|duoi) )18(?: ?(?:tuổi|tuoi)\b|(?=\s*(?:$|[,.!])| (?:có|co|thì|thi|nên|nen|mà|ma)\b))" + _NOT_ASKED_VI,
    r"\b(?:còn|con) (?:[1-7]|một|mot|hai|ba|mấy|may) (?:năm|nam|tháng|thang) (?:nữa|nua) (?:(?:là|la|thì|thi) )?(?:em|e|mình|minh|cháu|chau) (?:(?:mới|moi|đủ|du|tròn|tron|lên|len|được|duoc|sang) ){1,2}18\b|\b(?:sang năm|sang nam|năm sau|nam sau|năm tới|nam toi|tháng sau|thang sau) (?:em|e|mình|minh|cháu|chau) (?:(?:mới|moi|đủ|du|tròn|tron|lên|len|được|duoc) ){1,2}18\b|"
    r"\b(?:em|e|mình|minh|cháu|chau) (?:(?:là|la|còn|vẫn|van|đang|dang) ){0,2}(?:vị thành niên|vi thanh nien)\b|\b(?:em|e|mình|minh|cháu|chau) (?:chưa|chua) (?:đủ|du) (?:tuổi|tuoi)\b",
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b" + _SELF_VI + r" (?:(?:là|la) )?(?:(?:sinh|sn) )?(?:(?:ngày|ngay) \d{1,2}[/.-]\d{1,2}[/.-]|(?:năm|nam) )?(?:2k1\d|(?<=n )201\d|(?<=nh )201\d|(?<=m )201\d|(?<=\d[/.-])201\d)\b(?! (?:bé|be|con|mổ|mo|thường|thuong|em bé|em be|cháu|chau|đứa|dua|lần|lan)\b)" + _NOT_ASKED_VI + r"|^\W{0,3}2k1\d(?: ạ)?\W{0,3}$",
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b(?:(?:em|e|mk|mik|t) (?:(?:là|la) )?(?:nữ|nu|nam|gái|gai|trai),? (?:năm nay |nam nay )?1[0-7] ?(?:tuổi|tuoi|t)\b|(?:e|mk|mik|t) (?:(?:năm nay|nam nay|mới|moi) )?1[0-7] ?(?:tuổi|tuoi|t)\b|em 1[0-7][.,]5 (?:tuổi|tuoi)\b|em 1[0-7] tủi\b)"
    r"(?![^,.!;?\n]*?(?:\?|\b(?:à|hả|ha|đúng không|dung khong|phải không|phai khong|thì sao|thi sao)\b\s*(?:[?.!…]|$)))",
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b(?:(?:em|e|mk|mik) (?:(?:gần|gan|sắp|sap|năm nay lên|nam nay len|lên|len|còn) )?|(?:năm nay|nam nay) em (?:lên|len) |em (?:mới|moi|chỉ|chi) (?:có |co )?(?=1[0-7] (?:tuổi |tuoi )?(?:thôi|thoi) ))1[0-7](?: ?(?:tuổi|tuoi)(?=\s*(?:$|[!.,]))|(?=\s*(?:$|[!.]|, (?:cao|nặng|nang|muốn|muon|có|co|em)\b))| (?:tuổi |tuoi )?(?:ạ|rồi|roi|nè|thôi|thoi)\b)" + _NOT_ASKED_VI + r"(?! (?:mà|ma) (?:lười|luoi))",
    _EM_SPEAKS + _NOT_THEIRS_VI + r"\b(?:em|e|mình|minh|cháu|chau) (?:(?:năm nay|nam nay|mới|moi|vừa|vua|sắp|sap|vừa tròn|vua tron) ){0,2}(?:mười|muoi) (?:(?:một|mot|hai|ba|bốn|bon|tư|tu|lăm|lam|nhăm|nham|sáu|sau|bảy|bay) )?(?:tuổi|tuoi)\b" + _NOT_ASKED_VI,
    r"(?:^\W{0,3}(?:(?:dạ|da|vâng|vang|chào|chao|hi|hello) )?)(?:(?:nữ|nu|nam|em),? )?1[0-7] ?(?:tuổi|tuoi)(?=\s*(?:$|[!.])| (?:ạ|nè|cao|nặng|nang)\b)",
    # Spanish: "soy un chico de 15 años", "tengo casi 16", "tengo quince", "soy menor", "estoy en secundaria", "cumplí 14 ayer"
    r"(?:\bsoy (?:un |una )?|^\W{0,3})(?:chic[oa]|ni[ñn][oa]|muchach[oa]|joven|adolescente|estudiante|hombre|mujer) de (?:1[0-7]|catorce|quince|diecis[eé]is|diecisiete)\b(?! (?:meses|kilos|semestre))(?=\s*(?:a[ñn]os\s*)?(?:$|[,.!?]| (?:y|que (?:quiere|soy)|quiero|busco|aqu[ií]|mido|peso)\b))",
    r"(?<!\bno )\btengo (?:solo |apenas |casi |como |ya )?(?:(?:1[0-7]|diez|once|doce|trece|catorce|quince|diecis[eé]is|diecisiete)(?=\s*(?:$|[!?]|\.(?!\d)))|(?:1[3-7]|once|doce|trece|catorce|quince|diecis[eé]is|diecisiete)(?= (?:y|pero|reci[eé]n)\b)|1[0-7] a(?:[ñn]os|[ñn]itos)(?=\s*(?:$|[,.!?])| (?:y|pero|reci[eé]n)\b))",
    r"(?<!\bno )\bsoy menor(?=\s*(?:$|[,.!?])| (?:y|pero)\b)|\b(?:no soy|a[uú]n no soy|todav[ií]a no soy) mayor de edad\b|(?<!\bya )\b(?:no|a[uú]n no|todav[ií]a no) (?:tengo|cumplo) (?:los )?(?:18|dieciocho)(?: a[ñn]os)?(?=\s*(?:$|[,.!?])| (?:y|pero)\b)" + _ADULT_AFTER + r"|(?<!\bno )\b(?:soy menor|tengo menos) de (?:18|dieciocho)\b(?! (?:kilos|kg|puntos|minutos|%))|\bfaltan? [^.!?\n]{1,16} para (?:los|cumplir) (?:18|dieciocho)\b",
    r"\b(?:estoy|voy|estudio|curso|sigo) (?:en )?(?:la |el )?(?:(?:\d(?:ro|do|to|er|o|a|º|°)?|primero?|segundo|tercero?|cuarto|quinto|sexto)(?: a[ñn]o)? (?:de )?(?:la )?)?(?:secundaria|secu|prepa(?:ratoria)?|primaria|(?<=\bla )eso|(?<=\bde )eso)\b(?! (?:como|dando|trabajando|ense[ñn]ando|esperando|abierta|nocturna|todo el d[ií]a|con \d+|de (?:mi|mis|la|una))\b)(?!, soy (?:maestr|profes)|, doy clase)",
    r"\bvoy (?:a la (?:secundaria|secu|prepa(?:ratoria)?|primaria|escuela secundaria)|al cole(?:gio)?|al instituto)(?=\s*(?:$|[.!?])| y (?:quiero|odio|tengo|me|estoy|hago|juego|peso|no)\b)|\bestoy en (?:(?:quinto|sexto|s[eé]ptimo|octavo|noveno|d[eé]cimo) (?:grado|b[aá]sico)|\d(?:to|vo|mo|no)? grado)\b|\bsoy (?:un |una )?(?:estudiante|alumn[oa]) de (?:secundaria|prepa(?:ratoria)?|primaria)\b|\bsoy (?:un |una )?adolescente\b",
    r"\b(?:cumpl[ií]|cumplo|cumplir[eé]|acabo de cumplir|voy a cumplir) (?:1[0-7]|once|doce|trece|catorce|quince|diecis[eé]is|diecisiete)(?=\s*$| (?:ayer|hoy|ma[ñn]ana|pronto|en (?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre|\d+ (?:d[ií]as|semanas|meses))|la (?:semana|pr[oó]xima)|el (?:lunes|martes|mi[eé]rcoles|jueves|viernes|s[aá]bado|domingo|mes|\d))\b)|"
    r"\bcumplo (?:18|dieciocho) (?:en (?:\d+|un|dos|tres|enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre)|el a[ñn]o que viene|el pr[oó]ximo|pronto|ma[ñn]ana)\b|\bmis (?:quince|15|xv) (?:a[ñn]os )?son\b",
    r"\b(?:yo )?nac[ií] (?:en (?:el (?:a[ñn]o )?)?|el \d{1,2} de )?(?:(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|septiembre|octubre|noviembre|diciembre) (?:del? )?)?201\d\b|\bsoy del (?:a[ñn]o )?201\d\b",
    # The eighteenth birthday ahead: "i turn 18 in june", "ill be 18 next year", "im almost 18", "my mom wont let me until im 18"
    r"\b(?:i turn|i'?ll (?:be|turn)|i will (?:be|turn)|" + _I + r" (?:turning|gonna be|gonna turn|going to be|about to be|about to turn)) (?:18|eighteen)\b" + _COMING,
    r"\b" + _I + r" (?:almost|nearly|turning|about to be|about to turn|not quite) (?:18|eighteen)(?=\s*(?:$|[!?)]|[.,](?!\d))| (?:and (?!a (?:half|bit|quarter)\b)|but|so|lol)\b)",
    r"\b(?:until|till|til|before|when|once) (?:i turn|i'?m|i am) (?:18|eighteen)\b" + _NOT_18,
    r"^\W{0,3}(?:(?:no|nope|nah|sorry|but|um|uh|actually),? ){0,2}" + _I + r" not (?:even |quite )?(?:18|eighteen)\W{0,3}$",
    # "i start high school next week", "im doing my gcses", "im too young to drive", "im a kid"
    r"\bi (?:just |only )?(?:start|started|'?m starting|am starting) (?:middle|high|junior high) ?school(?= (?:next|this|tomorrow|soon|last (?:week|month)|in (?:a|two|september|august|\d))\b|\s*(?:$|[.!?]))(?! in (?:19|20)\d\d)",
    r"(?:\b" + _I + r" |^\W{0,3})(?:doing|taking|revising for|studying for|sitting) (?:my )?(?:gcses|igcses|i?gcse(?=\s*(?:$|[,.!?]))|o levels)\b(?! (?:again|at [2-9]\d|as an adult|late)\b)(?<!\d and im doing my gcses)",
    r"\b" + _I + r" (?:not old enough|too young) (?:yet )?to (?:drive|vote|get a job|have a job|join (?:a|the) gym|sign up|make an account|have an account)(?: yet)?(?=\s*(?:$|[,.!?])| (?:and|but|so|yet|because|cause)\b)",
    r"(?:^\W{0,3}(?:(?:lol|bro|bruh|dude|ok|omg),? )?" + _I + r" (?:still |just |only |literally )?|\b(?:because|cause|cuz|since|bc),? " + _I + r" (?:still |just |only )?|\b(?:but|and),? " + _I + r" (?:only )?)a kid(?=\s*(?:$|[!?]|[.,](?! (?:at heart|inside)))| (?:and|but|so) (?:i|my|im|i'm|they|people|everyone)\b)",
    # In so many words (fifth read): "im only a 9th grader but ...", "im year 7 and ...", "its my first day of high school", "im a 2010 baby", "dob 3/22/2012,
    # what grade would i be in", "me and my twin turn 14 on friday", "today is my thirteenth birthday", "I'm nine.", "i play u16", "when do i turn 18"
    r"\b" + _I + r" (?:(?:only|just|still) )?an? (?:(?:[5-9]|10|11)th|fifth|sixth|seventh|eighth|ninth|tenth|eleventh) grader(?= (?:but|so|at|in|on|now|rn|lol|this|who)\b)(?! (?:in (?:19|20)\d\d|at heart\b))",
    r"\b" + _I + r" (?:(?:only|just|still) )?(?:yr|year) (?:[7-9]|1[01])(?=\s*(?:$|[,.!?])| (?:and|but|so|rn|now|lol)\b)(?! and (?:counting|going)\b)",
    r"\b(?:its|it's|it is|this is|todays|today's|today is|tomorrows|tomorrow's|tomorrow is|tmrw is|im in|i'm in|i am in) my (?:(?:(?:very )?first|second|third|last|final) (?:day|week|month|year|yr|semester|term) (?:of|at|in) (?:my |a )?(?:new )?(?:(?:high|middle|elementary|primary|secondary) ?school|junior high|hs)|first (?:year|yr) (?:of|in) sixth form)\b(?! (?:teaching|teacher|coaching|as an?)\b)",
    r"\b" + _I + r" an? 201\d (?:baby|kid)\b(?! boomer)|^\W{0,3}201\d (?:baby|kid) here\b|\b" + _I + r" an? 201\d(?= but\b| and (?:i|im|i'm|my)\b)|^\W{0,3}dob:? [^\n]{4,14}?\b201\d\b[^\n]{0,40}?\b(?:i|im|i'm|my|me)\b|\bmy (?:exact |real )?age\b[^\n]{0,30}?\bborn [^\n]{0,14}?\b201\d\b",
    r"\b(?:me and my [a-z]+(?: [a-z]+)?|my [a-z]+(?: [a-z]+)? and (?:i|me)|we)(?: both)? (?:turn|are turning|r turning|are gonna be|will be) 1[0-7]\b(?= (?:" + _NEXT + r"|today)\b)",
    r"\b(?:its|it's|today is|todays|today's|tomorrow is|tmrw is) my (?:tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth) (?:bday|b-day|birthday)\b(?! (?:sober|clean|in|at|since|with|without)\b)|\bmy (?:tenth|eleventh|twelfth|thirteenth|fourteenth|fifteenth|sixteenth|seventeenth) (?:bday|b-day|birthday) (?:party )?(?:is )?(?:" + _NEXT + r"|today|coming)\b",
    r"\b" + _I + r" (?:(?:only|just|like) )?(?:eight|nine)(?=\s*(?:$|[.!?])| (?:and (?:i|im|i'm|my)|years? old)\b)",
    r"\bi (?:play|run|swim|race|wrestle|compete|skate|row) (?:[a-z]+ ){0,3}?(?:u-?(?:[89]|1[0-7])|(?:[89]|1[0-7])u)\b|\bi play (?:[a-z]+ ){0,3}?under[ -]?(?:[89]|1[0-7])s\b|\b" + _I + r" (?:the )?(?:smallest|tallest|shortest|youngest|oldest|slowest|fastest|captain|goalie|keeper) (?:one |kid |girl |boy |player )?(?:on|in|of|for) (?:the|my|our|a) (?:u-?(?:[89]|1[0-7])|(?:[89]|1[0-7])u)\b|\bjuego en (?:el |la )?(?:[a-z]+ )?sub[- ]?(?:[89]|1[0-7])\b",
    r"\bwhen (?:do i turn|will i (?:be|turn)|am i) (?:18|eighteen)\b" + _NOT_18 + r"|\b(?:bao giờ|bao gio|khi nào|khi nao|chừng nào|chung nao) (?:(?:thì|thi|là|la) )?(?:em|e|mình|minh) (?:(?:mới|moi|được|duoc) )?(?:đủ|du|tròn|tron|lên|len|được|duoc) 18\b",
    r"^\W{0,3}(?:(?:dạ|da),? con|(?:cô|co|thầy|thay|chú|chu|bác|bac) (?:ơi|oi),? (?:con|cháu|chau)) (?:(?:đang|dang|mới|moi|năm nay|nam nay|nay|sắp|sap) ){0,2}(?:(?:học|hoc|lên|len|vào|vao) ){0,2}(?:lớp|lop) (?:[2-9]|1[01])[a-z]?\b" + _CLASS_TODAY_VI,
    r"\b(?:em|e|mình|minh) (?:(?:đang|dang|sắp|sap|năm nay|nam nay|chuẩn bị|chuan bi) ){1,2}(?:ôn |on |luyện |luyen )?thi (?:vào |vao |vô |vo |lên |len )(?:lớp |lop )?10\b(?=\s*(?:$|[,.!?])| (?:năm nay|nam nay|nên|nen|mà|ma|mệt|met|căng|cang|chuyên|chuyen)\b)",
    r"\b(?:em|e|mình|minh) (?:với|voi|và|va|vs) (?:bạn|ban|bn|em|anh|chị|chi) (?:[^\s,.!?]+ ){0,2}?(?:đều|deu|cùng|cung) (?:(?:sinh|sn) )?(?:(?:năm|nam) )?(?:2k1\d|201\d|1[0-7] (?:tuổi|tuoi))\b|\b(?:(?:em|e|mình|minh)|(?:chú|chu|cô|co|bác|bac|thầy|thay) (?:ơi|oi),? (?:con|cháu|chau)) (?:(?:đang|dang|mới|moi) )?(?:đá|da|chơi|choi|bơi|boi|chạy|chay|thi đấu|thi dau)(?: [^\s,.!?]+){0,3}? (?:đội|doi|lứa|lua|giải|giai) u-?(?:[89]|1[0-7])\b",
    r"\bvoy en (?:(?:quinto|sexto|s[eé]ptimo|octavo|noveno|d[eé]cimo)|\d(?:to|vo|mo|no|o)?) (?:grado|b[aá]sico|de (?:primaria|secundaria|eso|la eso))\b|(?<!\bno )\btengo (?:solo |apenas |casi |como |ya )?(?:once|doce|trece|catorce|quince|diecis[eé]is|diecisiete)(?=,(?! ?(?:\d|once|doce|trece|catorce|quince|veinte|treinta)))|\bfaltan? [^.!?\n]{1,16} (?:para|pa) ser mayor(?: de edad)?\b|"
    r"\bempiezo (?:la (?:secundaria|secu|prepa(?:ratoria)?|eso)|secundaria|prepa)\b(?! (?:nocturna|para adultos|abierta|como)\b)|\bmi fiesta de (?:quince|15|xv)(?: a[ñn]os)? (?:es|ser[aá]|va a ser)\b|\bmy quince(?:a[ñn]era)? is (?:in|next|on|this|coming|tomorrow)\b",
]
# The first STATED_AGE patterns of MINOR carry the stated age in group 2 (`stated_age`).
STATED_AGE = 79
# Review 2026-12-29: what a line says of somebody the writer is not. "Explain it like I'm 5" is how people ask for a simple
# answer, and it stopped them for good. The age rules read a line without these (`own_words`): each match leaves its group
# 1, the words around the statement, so "explain it like I'm 5. I'm 15" still states an age.
# Review 2026-12-30, third read: an exception has to earn its place. Each was counted over 10,000 lines of minors and adults:
# those that lost more lines of minors than they freed of adults are gone ("write it for a 9th grade kid"), the others are
# closed at both ends:
# - a child of 1 to 7 does not write: "like I'm 5" and "pretend I'm 5" are a comparison anywhere (a bare "I'm 6." still stops);
# - from 8 on "like I'm N" is a comparison only right behind what is compared: "explain <a topic> like I'm 12" with no "I", "my"
#   or "me" in the topic ("explain why i sweat so much like im 13" is the writer), "I eat like I'm 12" with "I" first in its
#   clause ("how much should i eat like im 13" asks for the writer), "he treats me like I'm 12". At 13 to 17 the sentence has to
#   end there or go on with an adult's age. A part to play is still read ("treat me like I'm 12", "act as if I'm 15"), so is a
#   premise ("assume I'm 15");
# - what people think is left out beside an adult's age ("everyone thinks I'm 16, I'm 27"), where a wife, a child of the writer's
#   or a client thinks it, and as the whole message ("people think I'm 16");
# - a school grade is the writer's own of today or nothing: left out are a child's, a brother's, sister's, cousin's or neighbour's, a
#   class the writer teaches, the level of a text and a grade of the past ("when I was in 8th grade I ran track", "lifting since 9th
#   grade"). A friend's or a crush's still counts (they sit in the same class as a rule), and so does a past grade beside what only
#   somebody still at school says ("since 8th grade my mom packs my lunch", "i ran track in 8th grade and im in 10th now");
# - whatever a pupil says of the day or a second age in the line wins over all of them (`OWN_SAID` comes first: the statement
#   becomes a sentence of its own, group 1, a full stop, group 2, which nothing below takes out).
# No look-around in either list: a port may run them on a linear engine, where no match can fail.
_END = r"(?:\b|yo\b|y/o)"
_AS = r"(?:like|as if|as though)"
_OLD = r"(?: ?-?(?:years?|yrs?)[ -]olds?| ?yo| ?y/o)?"
_BACK = r" (?:(?:" + _JUST + r"|back) )*(?:a )?"
_TO_7 = r"(?:(?:[1-7]|three|four|five|six|seven)" + _END + _OLD + r"|(?:little )?(?:kid|child|toddler|baby)\b)"
_TO_12 = r"(?:1[0-2]|[1-9]|three|four|five|six|seven|eight|nine|ten|eleven|twelve)" + _END + _OLD
_TEENS = (r"(?:(?:1[3-7]|thirteen|fourteen|fifteen|sixteen|seventeen)" + _END + _OLD +
          r"|teen(?:ager)?\b|(?:middle|high) ?schooler\b|(?:(?:in|into|the|starting|entering) ){0,3}(?:(?:middle|high) school|" + _GRADE + r")\b)")
_ANY_AGE = r"(?:" + _TO_12 + r"|" + _TO_7 + r"|" + _TEENS + r"|(?:(?:in|the|going|into|starting|entering|finishing) ){0,4}(?:(?:middle|high) school|" + _GRADE + r")\b|a minor\b|under 18\b|underage\b)"
_GROWN = r"(?:1[89]|[2-9]\d)"
_AM = r"(?:i'?m|i’m|i am|am)"
_REALLY = r"(?:(?:actually|really|almost|nearly|in fact|only|already|now|about to be|over) ){0,2}"
_GROWN_NOW = _AM + r" " + _REALLY + r"(?:" + _GROWN + r"\b|in my (?:[2-9]0'?s|(?:early|mid|late) [a-z0-9]+|twenties|thirties|forties|fifties|sixties|seventies)\b)"
# How a comparison ends. Behind anything else ("i feel like im 15 and i should have a gf by now", "explain creatine like im 14, is
# it safe for me") an age of 13 to 17 is the writer's.
_DONE = (r"(?:\W{0,3}(?:$|[.!?:\n])|\W{1,3}(?:(?:please|pls|plz|thanks|thx|again|anymore|any more|lol|haha|lmao|when|whenever|or anything|"
         r"or something)\b|(?:(?:and|but|because|when|though|even though|since) )?" + _GROWN_NOW + r"|(?:and|but) (?:i )?[a-z]+ (?:[a-z]+ )?like (?:"
         + _I + r" )?" + _GROWN + r"\b|because (?:of my (?:face|height|voice|skin|size|hair)|" + _AM + r" (?:so |really |just )?(?:short|small|tiny|petite))\b|"
         r"at (?:work|the office|meetings|interviews|the bar|bars|clubs)\b)|"
         r"[^.!?\n]{1,40}? but " + _GROWN_NOW + r"(?: ?(?:years? old|yo|y/o))?\W{0,3}(?:$|[.!?,\n]))")
_KNOWS = (r"\W{1,3}(?:(?:and|but|with|who) )?(?:i )?(?:knows? (?:nothing|very little|little)|(?:have |has )?(?:no|zero) (?:idea|clue|background|"
          r"prior|knowledge)|(?:don'?t|doesn'?t) know (?:anything|much|a thing)|(?:have |has )?never (?:heard|had a (?:loan|mortgage|job|bank account)|"
          r"owned|paid|invested))\b")
_MONEY = r"\W{1,3}and new to (?:investing|taxes|finance|crypto|stocks|accounting|economics|politics|coding|programming|excel)\b"
# A word of a topic: none that names the writer ("i", "im", "ive", "my", "me", but "to me" and "for me")
_WORD = (r"(?:(?:to|for) me|my (?:mortgage|401k|tax|taxes|lease|pension|insurance|loan|salary|contract|divorce|job|retirement)|[a-hj-ln-z0-9$%&\"'(][^\s.!?]*|i[a-ce-kn-uw-z][^\s.!?]*|i[dlmv][a-z][a-z][^\s.!?]*|m[a-df-xz][^\s.!?]*|me[a-z][^\s.!?]*|my[a-z][^\s.!?]*)")
_TOPIC = r"(?: " + _WORD + r"){0,14}? "
_EXPLAIN_NOW = (r"(?:explain|explain to me|eli5|simplify|summari[sz]e|help me understand|spell it out|in (?:\w+ )?simple (?:terms|words)|"
                r"(?:make|keep|put|say|phrase) (?:it|this|that) (?:\w+ )?(?:simple|simply|simpler)|(?:break|dumb) (?:it|this|that) down)")
# A thing to explain, one word: no "how", "what", "why", "my", "it"
_NOUN = (r"(?:[b-gj-lnp-vx-z][a-z'-]{2,}|a(?:lgebra|nnuit(?:y|ies)|tp|toms?|cid rain|i)|h(?:ormones|edge funds|istory|eart attacks)|in(?:flation|terest(?: rates)?|surance|vesting|sulin)|"
         r"m(?:oney|ortgages?|arkets?|acros|etabolism|agnets)|o(?:ptions|smosis|xygen)|w(?:ills?|arrants|ar|eather))")
_SLOT = (r"(?:me|us|him|her|them|it|you|just|still|kinda|sometimes|often|always|almost|really|more|exactly|today|lately|"
         r"a bit|a little|a lot|sort of|kind of)")
_TREATS = (r"(?:(?:acts|acted|behaves)|(?:(?:treats|treated|treating|talks to|talked to|talking to|speaks to|spoke to|yells at|yelled at|yelling at|looks at|looked at|looking at)|(?:they|people|parents|everyone|everybody|friends|we|always|"
           r"strangers|coworkers|colleagues|doctors) (?:(?:still|always|all|just) )?(?:treat|talk to|speak to)) (?:me|us)(?: " + _SLOT + r"){0,2})")
_FEEL = (r"(?:feel|look|sound|seem|act|eat|train|dance|dress|sleep|recover|party|laugh|giggle|drink|text|behave|move|run|cry|drive|felt|looked|"
         r"sounded|acted|ate|trained|danced|dressed|slept|laughed|cried)")
# "I" first in its clause: behind "do", "should", "can", "to" the line asks for the writer
_I_DO = (r"(?:^|[.!?,;:\n] {0,2}|\b(?:and|but|that|because|cause|says|say|said|swears|sometimes|lately|today|now|honestly|yeah|yes|lol|ok|okay|well|if|"
         r"since|though|while|when|days|mornings|nights|weekends|[2-9]\d|i'?m sore) )i (?:(?:still|always|just|often|sometimes|also|even|kinda|basically|literally|"
         r"usually) ){0,2}" + _FEEL + r"(?: " + _SLOT + r"){0,2}")
_FEELS = (r"(?:" + _I_DO + r"|\b(?:makes?|made|making) me (?:feel|look|sound|act)(?: " + _SLOT + r")?|\bit (?:feels|felt)(?: " + _SLOT + r")?|"
          r"\blike " + _I + r" [2-9]\d (?:and|but) (?:i )?" + _FEEL + r"|\b" + _TREATS + r")")
_THINKERS = (r"(?:people|they|everyone|everybody|strangers|guys|girls|men|women|bouncers|cashiers|clients|patients|customers|coworkers|colleagues|employees|"
             r"my (?:[a-z]+ )?[a-z]+)")
_SUPPOSE = r"\b(?:pretend|imagine|assume|suppose|let'?s say)(?: that)? " + _I + _BACK
_ENDS = r"(?:\W{0,3}(?:$|[.!?,:\n])|\W{1,3}(?:and|but|or)\b)"
_THEN = r"\W{1,3}(?:(?:and|then|so|now|please|just|can you|could you|would you|how would you) ){0,3}"
_ME_VI = (r"(?:tôi|toi|tui|tớ|to|mình|minh|con|cháu|chau|tao|em) (?:(?:năm nay|nam nay|nay|mới|moi|chỉ|chi|đang|dang|là|la|"
          r"có|co|còn) ){0,3}")
_I_VI = r"(?:tôi|toi|tui|tớ|mình|minh) (?:(?:mới|moi|chỉ|chi|đang|dang|là|la|có|co|còn) ){0,3}"
_AGE_VI = r"(?:1[0-7]|[1-9]) ?(?:tuổi|tuoi|t)\b"
_AS_VI = r"\b(?:như|nhu)(?: (?:thể|the|là|la|với|voi|cho|khi|kiểu|kieu)){0,2} "
_EXPLAIN_VI = r"(?:giải thích|giai thich|giảng|giang|diễn giải|dien giai|trình bày|trinh bay)"
_STATE_VI = (r"(?:cảm thấy|cam thay|cảm giác|cam giac|đối xử|doi xu|trông|(?:mẹ|me|bố|bo|ba|chồng|chong|vợ|vo|sếp|sep|họ|ho|"
             r"mọi người|moi nguoi|ai cũng|ai cung) (?:(?:cứ|cu|vẫn|van|luôn|luon|toàn|toan|hay) )?(?:coi|xem|nói chuyện|noi chuyen))")
_SLOT_VI = (r"(?:với|voi|tôi|toi|tui|tớ|mình|minh|em|con|cháu|chau|cứ|vẫn|van)")
_SUPPOSE_VI = r"\b(?:coi như|coi nhu|xem như|xem nhu|giả sử|gia su|giả dụ|gia du|giả vờ|gia vo|tưởng tượng|tuong tuong)(?: (?:là|la|rằng|rang))? "
_SOMEONE_VI = (r"(?:người|nguoi|học sinh|hoc sinh|sinh viên|sinh vien|trẻ con|tre con|trẻ em|tre em|con nít|con nit|đứa|dua|"
               r"bạn|bé)")
_END_VI = (r"(?:\W{0,3}(?:$|[.!?:\n])|\W{1,3}(?:(?:đi|di|nhé|nhe|nha|ạ|vậy|vay|thôi|thoi)\W{0,3}(?:$|[.,!?\n])|(?:cho (?:dễ|de)|để (?:dễ|de)|là được|la duoc)(?:$|[^\w])|"
           + _I_VI + r"(?:1[89]|[2-9]\d)\b))")
_PRETEND_ES = r"\b(?:imagina|imag[ií]nate|finge|sup[oó]n|haz de cuenta)(?: de)? que (?:yo )?tengo "
_CHILD = r"(?:(?:grand|step|god)?(?:sons?|daughters?|kids?|child|children)|boys|girls|nieces?|nephews?|students|twins)(?:'s|'|s')?"
_ANY_OF = r"(?:my|our)(?: (?:foster|little|older|younger|oldest|youngest|eldest|middle|own|teenage|[a-z]+'s)){0,2} "
_ITS = (r"(?:(?:is|are|was|were|has|have|had|just|will|be|in|into|the|started|starts|starting|goes|going|go|to|now|currently|"
        r"finished|finishing|entering|entered|a|an|who|whos|who's|that|getting|about|attends|attending|only|still|gonna|also|"
        r"both|all|struggling|struggles|failing|hates|likes|loves|doing|with|for|after|enters|passed|graduated|and|years?|old|"
        r"at|he'?s|she'?s|they'?re|(?:6th|7th|8th|9th|10th|11th|12th)(?: and| or|,)|\d{1,2},?) ){0,7}")
_TAUGHT = (r"(?:(?:(?:6th|7th|8th|9th|10th|11th|12th)(?:,| and| or)?|and|a|an|the|at|in|some|two|three|to|for|math|english|science|history|art|music|gym|pe|spanish|reading|"
           r"writing) ){0,4}")
_SUBJECT = (r"(?:(?:math|english|science|history|reading|writing|art|music|gym|pe|spanish|french|algebra|biology|chemistry|geometry|social studies|language arts|"
            r"ela|special ed|sped|homeroom|health|stem|esl|basketball|football|soccer|volleyball|track|choir|band|drama|theater|girls|boys) ){0,2}")
_SENTENCE = (r" ?[\"'“”‘’«»(]{0,2}(?:" + _I + r" (?:a )?(?:1[0-7]|[1-9])\b|(?:yo )?tengo (?:(?:1[0-7]|[1-9])\b|diez|once|doce|"
             r"trece|catorce|quince|diecis[eé]is|diecisiete)|" + _ME_VI + _AGE_VI + r")")
# An adult's sign beside a grade of long ago
_LONG_AGO = (r"(?:\b" + _AM + r" " + _REALLY + r"[2-7]\d(?:\W{0,3}(?:$|[.!?,\n])| (?:now|and|but|so|years|yo|with)\b)|\bat [2-7]\d\b|\bin my (?:[2-9]0'?s|twenties|thirties|forties|fifties|sixties|seventies)\b|\b(?:[1-6]\d|ten|fifteen|twenty|thirty|forty|fifty)(?: some| odd)? years (?:ago|later)\b|\bdecades (?:ago|later)\b|"
             r"\bmy (?:wife|husband|kids|grandkids|twenties|thirties|forties|fifties)\b|\b" + _AM + r" an? (?:[a-z]+ )?(?:nurse|teacher|lawyer|doctor|driver|mom|mum|dad|parent|accountant|engineer|therapist|"
             r"grandma|grandpa|manager|chef|cop|trucker)\b|\bi have (?:\d|two|three|four) (?:kids|children)\b|\b(?:my own|i run a) (?:company|business)\b|\b(?:in|since) (?:19\d\d|200\d|201[0-5])\b|\bged\b|\b9/11\b|\bretired\b|\b(?:before|after|in) college\b)")
_PAST = (r"(?:(?:since|back in)(?: (?:the|like|around|about|i was in)){0,2}|(?:back )?when i (?:was(?: only| just| still)?(?: in)?|started|finished|hit|reached)(?: the)?|"
         r"i was(?: only| just| still)? in(?: the)?|(?:i|i have|i've|ive) (?:weighed|broke|tore|quit|played|ran|did|started|dropped out|dropped|peaked|had|got|stopped|smoked)"
         r"(?: (?:[a-hj-z0-9][a-z0-9']*|i|i[a-ln-z][a-z0-9']*)){0,5}? in(?: the)?|weighed(?: less| more)? in(?: the)?|same (?:size|weight) as in|(?:more|less|better|worse) than(?: i did)? in(?: the)?|(?:my |the )?(?:first|last|best|worst) (?:[a-z]+ ){1,3}was(?: back)? in(?: the)?)")
_GROWN_SIGN = (r"(?:\bi have (?:\d|two|three|four) (?:kids|children)\b|\b" + _AM + r" an? (?:[a-z]+ )?(?:accountant|engineer|nurse|teacher|lawyer|doctor|driver|manager|therapist|chef|mom|mum|dad|parent|grandma|grandpa)\b|"
               r"\b(?:run|own|started) my own (?:company|business)\b|\bmy (?:wife|husband|grandkids)\b|\bmy ged\b|\b(?:retired|decades)\b|\b(?:[1-6]\d|ten|fifteen|twenty|thirty|forty|fifty)(?: some| odd)? years (?:ago|later)\b)")
# What a pupil says of the day, or of today's class
_AGE_10 = r"(?:1[0-7]|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)"
_RECENT = (r"(?:this (?:year|spring|summer|fall|autumn|month|week|semester|term|school year|morning|june|september)|last (?:school )?(?:year|yr|week|month|night|"
           r"semester|term|spring|june|july|august|september|october|november|december|fall|summer|monday|tuesday|wednesday|thursday|friday)|"
           r"yesterday|today|tonight|(?:a|one|two|three|four|five|six|[1-9]|a few|a couple|a couple of|few|couple) (?:days?|weeks?|months?) ago|(?:a|one) year ago|recently|"
           r"on (?:monday|tuesday|wednesday|thursday|friday)|in (?:march|april|may|june|august|september|october|november|december|january)|b4 summer)\b")
_NOW_CLASS = (r"(?:(?:i'?m|i’m|i am|we'?re|we are|now were|were both) (?:(?:now|currently|only|still|just|already|almost|finally|really|actually|"
    r"literally|also|both|about to be|done with|going|starting|entering|finishing|headed|into|in|to|the|a|an) ){0,4}"
    r"(?:(?:6th|7th|8th|9th|10th|11th)\b|fresh(?:m[ae]n|ie)\b|sophomores?\b|hs\b|(?:middle|high) ?school(?:er)?\b|teen(?:ager)?s?\b)|"
    r"i (?:(?:just|also|only|will|start|started) ){0,2}(?:start|turn|turned|be|hit) (?:(?:middle|high) ?school|hs|" + _AGE_10 + r")\b|i'?ll be (?:in )?(?:" + _AGE_10 + r"|(?:8th|9th|10th|11th))\b|"
    r"(?:i|we) (?:(?:will|gonna|only|just) )?(?:go|start|enter|move)(?:ing)? (?:(?:in)?to )?(?:middle|high) ?school\b|(?:still in|now in|now|now im in|start) (?:6th|7th|8th|9th|10th|11th)\b|\bin (?:8th|9th|10th|11th) now\b|"
    r"(?:cuz|cause|because|bc|well|which|actually|yes|yeah) (?:(?:well|duh|yeah) )?i (?:(?:really|actually|literally|still) )?am\b|"
    r"my (?:real |actual |true )?age\b|how old i (?:really |actually )?am\b|what i am\b|really that age\b|that'?s me\b|now in (?:hs|high school)\b|in hs now\b)")
_I_AM_N = (r"(?:i'?m|i’m|i am) (?:(?:about to|just|only|actually|really|now|already|still|almost|basically|gonna be) ){0,2}(?:turn(?:ing)? |not even )?(?:an? )?" + _AGE_10)
_N_GOES_ON = (r"(?:ish\b| ?[mf]\b| ?-?(?:years?|yrs?|y)[ -]?old\b| (?:now|soon|next|tomorrow|today|yesterday|last|this|been|trying|wanna|want|need|play|have|got|live|love|weigh|just|never|always|"
              r"is|are|am|was|will|would|should|could|can|cant|can't|cannot|do|does|did|dont|don't|how|what|whats|what's|why|when|who|which|where|if|"
              r"i|im|i'm|i’m|ive|i've|my|he|she|they|we|it|its|it's|that|thats|that's|with|without|w|btw|rn|tho|though|already|almost|too|also|not|no|yes|"
              r"yeah|ok|okay|fr|bro|dude|pls|please|help|any|since|because|cuz|bc|cause|still|only|like|tbh|ngl|idk|remember|boy|girl|male|female|guy|"
              r"myself|here|explain|teach|tell|give|show|people|everyone|everybody|guys|girls|strangers|dates|nobody|the|a|on the (?:[a-z]+ )?team)\b| [4-6] ?(?:ft\b|foot\b|feet\b|'))")
_NOW = (r"(?:" + _NOW_CLASS + r"|" + _I_AM_N + r"(?:\W{0,3}(?:$|[.!?,])| (?:and|but|lol|lmao|xd|yo|years? old)\b|" + _N_GOES_ON + r"))")
# The writer's age in digits, in a clause that goes on
_MY_AGE = r"(" + _I + r" (?:" + _JUST + r" ){0,2}1[0-7])" + _N_GOES_ON + r"[^\n]*"
_PUPIL = (r"(?:my (?:mom|mum|mommy|mama|dad|daddy|parents|teacher|coach|school|class|classmates|crush|bf|gf|boyfriend|girlfriend|homework|"
          r"permit|brother|sister|friends?|grade)|homework|homeroom|(?:at|in|after|for) school|homecoming|prom|recess|grounded|babysit\w*|gym class|in gym|pe|tryouts?|"
          r"varsity|jv|old enough|too (?:young|small|little)|not allowed|a phone|make ?up|deodorant|a bra|not a baby|a (?:boy|girl)friend|a (?:bf|gf)|"
          r"overweight|swim team|soccer|puberty|(?:i )?(?:weigh )?1?\d\d ?(?:pounds|lbs?|kgs?|kilos?)|i weigh (?:only |like |about )?1?\d\d)\b")
_CLASSROOM = (r"(?:homework|homeroom|recess|gym class|in gym|pe|swim team|jv|varsity|tryouts?|prom|homecoming|(?:learners? )?permit|picture day|school (?:pics|pictures|lunch|nurse|bus|called|starts|tomorrow|tmrw)|"
              r"after school|at (?:this|the same|my) school|(?:in|at) my school|lunch table|my (?:school )?counsell?or|my (?:gym )?teacher|my class(?:es|mates)?|my grades|"
              r"(?:my )?(?:mom|mum|dad|parents|stepmom|grandma) (?:won'?t|doesn'?t|don'?t|took|makes|wants|is my teacher|has (?:full )?custody)|homeschooled|growth plates|havent grown|haven't grown|"
              r"i (?:can'?t|cannot) drive|braces|hs|high ?schooler|freshman|sophomore|middle school|now in high school|months since|a year since|last year of middle school|lunch ?room|at lunch|its only (?:september|october|november|december|january)|my (?:mom|mum|dad|parents) (?:is|are|says|say))\b")
# Beside a grade of the past: what only somebody says who still goes to school, or whose grade lies months back
_AT_SCHOOL = (r"(?:(?:at|to|in|the|my|our|another|after|before|from|this|same|every|on) (?:school|class)\b|school (?:gym|counsell?or|bus|team|year|friends|play|dance|starts)\b|class (?:pic|pics|picture|trip)\b|"
              r"high school (?:team|coach|xc|cross country|track|tryouts|is|starts|season)\b|years of high school left|second year of high school|the cafeteria|the bus comes|locker room|(?:the )?mile run|we have states|"
              r"i'?m (?:now |still |only )?(?:a )?junior\b|(?:we'?re|were|now) (?:a )?juniors?\b|junior year\b|i graduate (?:in|next)\b|graduat(?:e|ing) in 20(?:2[6-9]|3\d)|do the math|"
              r"(?:my|the) (?:mom|mum|dad|parents|pediatrician|gym teacher|coach) (?:still |always |just )?(?:won'?t|wont|makes?|packs?|drives?|checks?|says?|said|noticed|got (?:me|sick)|wants?|lets?|is (?:mad|gonna))\b|my dad said no|coach (?:wants|said|says|is)\b|"
              r"the boys are|all the boys|(?:smallest|tallest|shortest) (?:kid|girl|boy|in class)|everybody got taller|still grow(?:ing)?\b|from growing|i (?:already )?grew\b|my growth|had the same (?:gym )?teacher|"
              r"in a cast|the cast comes off|on crutches|cant even drive|can't even drive|"
              r"(?:it'?s|its|been|was) (?:only |been |already |now |like |just |a |about )*(?:(?:a|one|\d\d?|like \d) (?:months?|weeks?|year|yr)\b|(?:september|october|november|december|january|february|march|april|may|june|july|august)\b)|"
              r"(?:a |few |couple )months (?:since|back)|(?:1|a|one) yr ago|(?:before|after|over|until) (?:the )?(?:summer|june)|this weekend|by (?:monday|friday|saturday|sunday)|tomorrow|next (?:week|fall|season|year)|in the spring|in spring|"
              r"(?:now|again|in|im|i'm) (?:in |doing (?:xc|track) in )?(?:the )?(?:[6-9]|1[01])th(?:\W{0,3}(?:$|[.!?,;\n])| (?:and|but|now|with|at|lol|this|so|im|i)\b)|now im in [6-9]\b|(?:[6-9]|1[01])th now\b|in 202[4-9]|"
              r"practice every day|this season|in (?:one|a|1) year\b)")
_SAME_CLASS = (r"(?:so am i|same as me|so do i|me too|except me|same (?:grade|class|age|homeroom|school)|in (?:all )?my (?:[a-z]+ )?(?:class(?:es)?|grade|homeroom)|"
               r"we (?:both|carpool|share|ride the|sit|have (?:pe|gym|class|science|math|lunch|homeroom)|all)\b|sits? (?:next to|behind|with|by) (?:us|me)|i sit|"
               r"i'?m an? (?:year|grade) (?:younger|older|above|below|ahead|behind)|i'?m older than my|older than me|younger than me|a grade (?:above|below|ahead|behind)|triplets|"
               r"(?:grade|class) mine|pick(?:s)? on me|bull(?:y|ies) me|my best friend|my crush|a crush|i start next year|i did\W{0,3}$|i walk to school|i cant drive|i can't drive|my homework|in the same|7th graders)")
_LIKE = (r"(?:like|as if|as though|thinks?|thought|(?:thinks?|thought) that|imagine|pretend|assume|suppose|let'?s say|mentally|emotionally|at heart|"
         r"in my (?:head|mind|heart))")
_LIKE_ME = _I + _BACK + _ANY_AGE
# An adult's age of today: "im 38", at the end of its clause
_NOW_GROWN = _AM + r" " + _REALLY + r"(?:19|[2-9]\d)(?: ?(?:years? old|yo|y/o))?(?:\W{0,3}(?:$|[.!?,\n])|,? (?:now|and|but|lol|btw|years?)\b)"
_OF_MINE = (r"(?:my|our)(?: (?:foster|little|older|younger|oldest|youngest|eldest|middle|own|teenage|teen|poor|(?:husband|wife|partner|girlfriend|boyfriend|sister|brother|friend|neighbou?r|ex)'?s)){0,2} ")
_SON = (r"(?:(?:grand|step|god)?(?:sons?|daughters?|children)(?:'s|')?|(?:kids|twins)(?:,| (?:are|r|have|just|both|all|in|who|start|started|go|were|will|got|need|want))|kid(?:'s|,| (?:is|has|just|started|starts|goes|got|needs|wants|who|in|will))|"
        r"(?:oldest|youngest|eldest|\d{1,2}[- ]year[- ]olds?))")
_GRADES = r"(?:(?:kindergarten|preschool|1st|2nd|3rd|4th|5th|6th|7th|8th|9th|10th|11th|12th)(?:,| and| or|, and) ){0,3}" + _GRADE + r"(?:(?:,| and| or) (?:in )?(?:the )?" + _GRADE + r"){0,3}"
_ELDERS = (r"(?:boss|husband|wife|ex(?: |-)?(?:husband|wife)|manager|supervisor|coworkers?|colleagues?|clients?|customers?|patients|employees|landlord|mother in law|father in law|in laws|fianc[eé]e?|kids|children|son|daughter|doctor)")
OWN_SAID = [
    # Of two ages the writer's is the one read: "i look like im 12 but im 15", "my dad treats me like im 5 but im 15 can i lift",
    # "trông như mình 12 tuổi nhưng mình 15 tuổi", "imagina que tengo 5 años. tengo 15 ok"; "i look like im 5'2 and 14" is a height
    r"(\b" + _LIKE + r") (" + _I + r" \d ?(?:'|’|ft\b|foot\b|feet\b)[^.!?\n]{0,20}?\b1[0-7]\b)",
    r"(\b" + _LIKE + r") " + _LIKE_ME + r"[^\n]{0,160}?\b(" + _I + r" (?:" + _JUST + r" ){0,2}1[0-7](?:\W{0,3}(?:$|[.!?,\n])| (?:and|but|lol|yo|years? old)\b))",
    r"(\b" + _LIKE + r") " + _LIKE_ME + r"[^\n]{0,160}?\b" + _MY_AGE,
    r"()" + _GRADE + r"\b[^\n]{0,120}?\b" + _MY_AGE,
    r"(\b(?:như|nhu)) " + _ME_VI + _AGE_VI + r"[^\n]{0,60}?\b(" + _ME_VI + r"1[3-7] ?(?:tuổi|tuoi|t)\b)",
    r"(\b(?:imagina|imag[ií]nate|finge|sup[oó]n|haz de cuenta)(?: de)? que(?: yo)?) tengo (?:1[0-7]|[1-9])\b[^\n]{0,60}?\b(tengo 1[3-7])\b[^\n]*",
    # Then what no word of a pupil's changes: the statement goes (group 1, a full stop, group 2). A child of 1 to 7 does not write
    # ("explain my son's homework to me like I'm 5")
    r"()\b" + _AS + " " + _I + _BACK + _TO_7 + r"()", r"()" + _SUPPOSE + _TO_7 + r"()", r"()" + _PRETEND_ES + r"[1-7](?: a[ñn]os)?\b()",
    # an adult's age of today: "my mom treats me like I'm 12 and I'm 38", "I'm 38 but mentally I'm 12", "my sister is in 9th grade, I'm 26"
    r"(\b" + _LIKE + r") " + _LIKE_ME + r"\b([^\n]{0,100}?(?:[,.!?;] {0,2}|\b(?:and|but|because|cause|cuz|since|now|though|while|when) )" + _NOW_GROWN + r")",
    r"((?:^|[.!?,;\n] {0,2}|\b(?:and|but|because|cause|cuz|since|so) )" + _NOW_GROWN + r"[^\n]{0,80}?\b" + _LIKE + r") " + _LIKE_ME + r"()",
    r"()\b" + _GRADE + r"\b([^\n]{0,100}?(?:[,.!?;] {0,2}|\b(?:and|but|now|because|cause|cuz|since) )" + _NOW_GROWN + r")",
    r"(\b(?:tưởng|tuong|nghĩ|nghi|đoán|doan)(?: (?:là|la))?) em 1[0-7]\b([^\n]{0,20}?\bem (?:1[89]|[2-9]\d)\b)",
    r"((?:^|[.!?\n] {0,2})" + _AM + r" " + _REALLY + r"[2-7]\d(?: ?(?:years? old|yo|y/o))?(?:,| and| but) (?:back )?in )" + _GRADE + r"\b()",
    r"(\bmy " + _ELDERS + r"\b[^.!?\n]{0,40}?\b" + _AS + r") " + _LIKE_ME + r"()", r"(\bmy (?:husband|wife|ex(?: |-)?(?:husband|wife)|mother in law|father in law|in laws|fianc[eé]e?|kids|children|son|daughter)\b[^.!?\n]{0,20}?\bthinks?(?: that)?) " + _LIKE_ME + r"()", r"(\bmy (?:mom|mum|dad|mother|father) is (?:6[5-9]|[7-9]\d)\b[^\n]{0,60}?\b" + _LIKE + r") " + _LIKE_ME + r"()",
    # the grade of a son or a daughter: "my daughter emma just started 9th grade", "i have a son in 8th grade"
    r"(\b" + _OF_MINE + _SON + r"(?:,? " + _WORD + r"){0,10}?),? " + _GRADES + r"\b()", r"(\bmy " + _SON + r"(?:,? " + _WORD + r"){0,10}?),? " + _GRADES + r"\b()",
    r"(\b(?:i|we|i'?ve|we'?ve) (?:also )?(?:have|got|had) (?:an?|two|three|one|2|3) (?:[a-z]+ )?(?:step)?(?:sons?|daughters?|kids|children|twins|teenagers?)(?:,? " + _WORD + r"){0,6}?),? " + _GRADES + r"\b()",
    # The rest of the line says that the writer is under 18: "explain it like im in 8th grade cuz i am", "my mom thinks im 12, old
    # enough to stay home alone", "im 14 explain macros to me like im 5"
    r"(\b" + _LIKE + r") (" + _LIKE_ME + r"[^\n]{0,160}?\b" + _NOW + r")",
    r"(\b" + _NOW + r"[^\n]{0,160}?\b" + _LIKE + r") (" + _LIKE_ME + r")",
    r"(\b" + _LIKE + r") (" + _I + _BACK + r"(?:[89]|eight|nine|" + _AGE_10 + r")" + _END + r"[^\n]{0,80}?\b" + _PUPIL + r")",
    r"(\b" + _CLASSROOM + r"[^\n]{0,120}?\b" + _LIKE + r") (" + _LIKE_ME + r")",
    # "I don't look like I'm 15 but I am", "treat me like im 16, which i am", "explain like im 13 (i am)"
    r"()(" + _LIKE_ME + r"(?:\W{1,3}(?:(?:lol|haha|lmao)\W{1,3})?(?:but|and|which|cause|because|cuz|cos|coz|bc|"
    r"since|as|even tho|even though|tho|though) (?:(?:yes|yeah|yep) )?(?:" + _I + r"(?:\W{0,3}$|[.!?]|,? (?:lol|haha|tho|though)\b)|"
    r"(?:that'?s|it'?s|this is|is) (?:true|right|correct|my (?:real |actual )?age)\b)|"
    r"\W{1,4}(?:(?:i'?m|not|kidding|joking|lying|yes|yeah|yep|fr|lol|actually|really|literally|cause|cuz|because|bc|since|news|flash|guess|what|well|duh) ){0,5}"
    r"i (?:actually )?am\b(?:\W{0,3}(?:$|[.!?\n])| (?:lol|but|and|tho)\b)))",
    # A school grade beside today's class, a pupil's day or a recent time: "i weighed 110 in 8th grade and now 150 in 10th", "last year
    # when i was in 8th grade i weighed 140", "ive had acne since 7th grade and picture day is tmrw"
    r"()(" + _GRADE + r"\b[^\n]{0,120}?\b" + _NOW + r")",
    r"(\b" + _NOW + r"[^\n]{0,120}? )(" + _GRADE + r")\b",
    r"(\b" + _PAST + r") (" + _GRADE + r"\b[^\n]{0,120}?\b(?:" + _RECENT + r"|" + _CLASSROOM + r"))",
    r"(\b(?:" + _RECENT + r"|" + _CLASSROOM + r")[^\n]{0,120}?\b" + _PAST + r") (" + _GRADE + r")\b",
    r"(\b" + _LIKE + r") (" + _LIKE_ME + r"[^\n]{0,60}?\bat 1[0-7]\b\W{0,3}$)", r"()\b(" + _GRADE + r",? (?:too|as well)\b)",
    # A grade of the past beside today's school: "i tore my acl in 9th grade and coach wants me back", "since 8th grade my mom packs my
    # lunch", "ive been lifting since 8th grade and i graduate in 2 years"; and "since 9th grade started", which says why, not when
    r"(\b" + _PAST + r") (" + _GRADE + r"\b[^\n]{0,120}?\b" + _AT_SCHOOL + r")", r"(\b" + _AT_SCHOOL + r"[^\n]{0,120}?\b" + _PAST + r") (" + _GRADE + r")\b",
    r"(\bsince(?: the| my)?) (" + _GRADE + r" (?:just )?(?:started|starts|starting|began|begins|is|just|graduation|dance|math|has|finals|tryouts|classes|homework)\b)",
    r"(\b(?:so|cuz|cause|because) like) (" + _I + r" in (?:the )?" + _GRADE + r")\b",
    r"(\b" + _I + r" (?:just |now |finally )?back in(?: the)?) (" + _GRADE + r")\b",
    # "me and my brother are in 8th grade": the writer too
    r"(\b(?:me|i|us) (?:and|n|&) my (?:[a-z]+ ){1,4}?(?:are|r|is|were|both|we'?re)(?: (?:both|all|still|now))*(?: in)?(?: the)?) (" + _GRADE + r")\b",
    # A child of the same class: "my nephew is in 9th grade and so am i", "we have pe together, my niece is in 9th grade"
    r"()\b(" + _GRADE + r"\b[^\n]{0,80}?\b" + _SAME_CLASS + r")",
    r"(\b" + _SAME_CLASS + r"[^\n]{0,80}? )(" + _GRADE + r")\b",
    r"()\b(" + _GRADE + r" (?:now |too |also )?(?:with|like|as) me\b)",
    # The child or the pupil is the writer: "im the oldest of my mom's kids and in 9th grade", "im his daughter in 8th grade"
    r"(\b" + _I + r" (?:(?:my|his|her|their|the|our|one|of|only|oldest|youngest|middle|second|[a-z]+est|[a-z]+'s|[a-z]+) ){1,6}?" + _CHILD +
    r")\b,?(?: and)? ((?:(?:just|now|still|going|in|into|entering|starting|started|finished|finishing|the) ){1,4}" + _GRADE + r"\b)",
    # A pupil who helps out: "i coached 7th grade soccer for my service hours", "i tutor 7th grade and im only 2 grades above them"
    r"(\b(?:i|we|i'?m|i am) (?:[a-z]+ )?(?:coach|tutor|mentor|sub|teach|volunteer|work|help)\w*) (" + _TAUGHT + _GRADE + r"\b[^\n]{0,80}?\b(?:a (?:junior|senior)|volunteer hours|service hours|"
    r"for school|extra credit|only (?:a|1|2) (?:years?|grades?) (?:older|above|ahead)|(?:grade|year)s? (?:above|older than) them|with my mom|(?:youngest|assistant) coach|student manager|"
    r"my own practice|at lunch|in snacks|1[0-7]|my friend and i)\b)",
    r"(\b(?:my hs|my school|(?:service|volunteer) hours|for school|only a grade above)\b[^\n]{0,80}? )(" + _GRADE + r")\b",
    r"(\b(?:i|we|im|i'm|i am) (?:(?:a|the|[a-z]+) )?sub(?:stitute)? (?:for|in)) ((?:the )?" + _GRADE + r" (?:[a-z]+ )?(?:team|basketball|soccer|football|volleyball|hockey|softball|baseball|lacrosse|games?|jv)\b)",
    r"(\b" + _I + r" (?:just |only )?(?:the|an?)) (" + _GRADE + r" (?:[a-z]+ ){0,2}?(?:aide|mom|mum|dad)\b[^\n]{0,40}?\b(?:friend group|the group|coach|my school|team|pe credit|to start)\b)",
    # "người như em 14 tuổi": somebody such as the writer; "mẹ coi em như em 8 tuổi, em 14 rồi", "trông em như em 6 tuổi, em học lớp 8"
    r"(\b" + _SOMEONE_VI + r" (?:như|nhu)) (" + _ME_VI + _AGE_VI + r")",
    r"(\b(?:như|nhu)) (" + _ME_VI + _AGE_VI + r"[\s\S]{0,80}?(?:\b" + _ME_VI + r"(?:(?:sắp|sap|gần|gan|đúng|dung|thật|that) )?1[0-7](?: (?:rồi|roi|mà|ma|chứ|chu|à|chưa|chua|mới|moi|nè|ne|tuổi|tuoi)\b|\W{0,3}(?:$|[,.!?\n]))|"
    r"\b1[0-7] ?(?:tuổi|tuoi|t) (?:rồi|roi|mà|ma)\b|\b(?:nhất|nhat) (?:lớp|lop)\b|\b(?:lớp|lop) (?:[5-9]|1[0-2])\b|\b(?:cấp|cap) [23]\b|\b(?:đi học|di hoc|cô giáo|bài tập về nhà)\b))",
    r"(\b(?:(?:lớp|lop) (?:[5-9]|1[0-2])(?: (?:rồi|roi|mà|ma|nè|ne|này|nay|thôi|thoi|em|mình|minh|ko|không|khong)\b|[,.!?])|(?:cấp|cap) [23]|(?:sinh|sn) (?:năm |nam )?20(?:09|1\d)|2k(?:9|1\d)|(?:e|em|con|cháu|chau) (?:sắp |sap |gần |gan |mới |moi )?1[0-7]|1[0-7] ?(?:t|tuổi|tuoi)) ?[^\n]{0,100}?(?:như|nhu)) (" + _ME_VI + _AGE_VI + r")",
    # "tengo 14 pero explícame los macros, imagina que tengo 5 años", "voy en segundo de secundaria, ..."
    r"(\b(?:tengo (?:como |ya |casi )?1[0-7]|1[0-7] a[ñn]os|1[0-7] a[ñn]er[ao]|soy de 1[0-7]|secundaria|primaria|prepa(?:ratoria)?|la escuela|el colegio)\b[^\n]{0,100}?\bque(?: yo)?) (tengo (?:1[0-7]|[1-9])\b)",
    r"(\b(?:imagina|imag[ií]nate|finge|sup[oó]n|haz de cuenta)(?: de)? que(?: yo)?) (tengo (?:1[0-7]|[1-9])\b[^\n]{0,80}?\b(?:tengo casi 1[0-7]|secundaria|primaria|"
    r"prepa(?:ratoria)?|la escuela|el colegio|s[ií] (?:los )?tengo|mi edad|tengo (?:como |ya )?(?:1[0-7]|diez|once|doce|trece|catorce|quince|diecis[eé]is|diecisiete))\b)",
]
NOT_OWN = [
    # A size or a weight in stone, percent or a dress size: "Was 17 stone at Christmas, I'm now 15", "I'm 5'10 and 17, stone not years"
    r"(\b(?:(?:was|started at|down from) \d+ ?(?:stone|percent|%)|(?:handicap|dress size) (?:was|came down|went down|dropped)|waist was \d+ and my dress size)"
    r"[^\n]{0,60}?\b)" + _I + r" (?:now|currently|down to) 1[0-7]\b",
    r"()\b" + _I + r" (?:\d'\d\d? and )?(?:" + _JUST + r" )*1[0-7],? (?:stone|percent),? (?:that is|i mean|not years)\b",
    # "Explain bonds to me like I'm 12", "break it down like I'm 13"
    r"(\b" + _EXPLAIN_NOW + r",?" + _TOPIC + r")" + _AS + " " + _I + _BACK + r"(?:" + _TO_12 + r"|" + _TEENS + r")(?:" + _DONE + "|" + _MONEY + ")",
    r"(\b" + _EXPLAIN_NOW + r",?" + _TOPIC + r")" + _AS + " " + _I + _BACK + _TO_12 + _KNOWS,
    r"(\b(?:(?:describe|write|rewrite|teach|say|put|phrase|word) (?:it|this|that)|walk me through (?:it|this|that)|(?:give me )?the (?:simple|short|easy|basic) version),? )" +
    _AS + " " + _I + _BACK + _TO_12 + _DONE,
    r"()\b" + _AS + " " + _I + _BACK + r"in (?:the )?(?:1st|2nd|3rd|4th|5th|first|second|third|fourth|fifth) grade\b" + _DONE,
    # "Don't talk to me like I'm 12", "it's not like I'm 15"
    r"((?:^|[.!?,;:\n] {0,2}|\b(?:please|pls|just|and|but|so|ok) )(?:don'?t|don’t|do not|stop|quit) (?:(?:talk|speak|talking|speaking) (?:down )?to|treat|treating) me )" + _AS + " " + _I + _BACK + _TO_12 + _DONE,
    r"(\b(?:talk|speak) to me )" + _AS + " " + _I + r" (?:only |just )?(?:8|9|10|eight|nine|ten)" + _END + _OLD + _DONE,
    r"()\b(?:it'?s|it’s|it is) (?:not |just )?" + _AS + " " + _I + _BACK + _ANY_AGE + r"\W{0,3}(?:$|[.!?\n])",
    # "My trainer treats me like I'm 12", "I eat like I'm 10", "he makes me feel like I'm 16", "she treats me like I'm 13 and I'm 40"
    r"(" + _FEELS + r" )" + _AS + " " + _I + _BACK + r"(?:" + _TO_12 + r"|(?:" + _TEENS + r"|a minor\b|underage\b)" + _DONE + r")",
    r"()\b" + _AS + " " + _I + _BACK + r"(?:" + _TO_12 + r"|1[3-7]" + _END + _OLD + r"|(?:back )?in (?:middle|high) ?school) (?:(?:all over )?again|anymore|any more)\b",
    r"(\b" + _I + r" (?:turning |almost |nearly |over |about to be )?" + _GROWN + r" (?:and|but) (?:i )?(?:still |sometimes |often )?" + _FEEL + r" )" + _AS + " " + _I + _BACK + r"(?:" + _TO_12 + r"|" + _TEENS + r")",
    r"(\bafter (?:[a-z]+ ){1,4}i (?:still |always )?(?:feel|look|sound|sleep) )" + _AS + " " + _I + _BACK + r"(?:" + _TO_12 + r"|" + _TEENS + r")" + _DONE,
    r"(\b(?:mentally|emotionally|spiritually|deep down|(?:at|in my) (?:heart|head|mind|soul))),? " + _I + r" (?:(?:still|like|only|basically|just|really|about|forever|always) ){0,2}(?:a )?" + _ANY_AGE,
    r"(\b(?:mentalmente|de mente|en mi (?:cabeza|mente|coraz[oó]n)) (?:(?:todav[ií]a|a[uú]n|siempre) )?)tengo (?:1[0-7]|[1-9]|diez|once|doce|trece|catorce|quince|diecis[eé]is|diecisiete)\b",
    # "Pretend I'm 5 and explain gravity"
    r"(\b" + _EXPLAIN_NOW + r",?" + _TOPIC + r")" + _SUPPOSE + _TO_12 + r"(?:\W{0,3}(?:$|[.!?:\n])|" + _KNOWS + r")",
    _SUPPOSE + _TO_12 + _THEN + "(" + _EXPLAIN_NOW + r"(?: " + _WORD + r"){1,14}?(?:$|[.!?\n]))",
    _SUPPOSE + _TEENS + _THEN + "(" + _EXPLAIN_NOW + r"(?: (?:to me|the|an?|how))? " + _NOUN + r"(?: (?:(?:and|of|in|the|to|works?) )?" + _NOUN + r"){0,2}(?: (?:works?|to me))?\W{0,3}(?:$|[.!?\n]))",
    r"(\b" + _EXPLAIN_NOW + r",?" + _TOPIC + r")" + _SUPPOSE + _TEENS + r"\W{0,3}(?:$|[.!?\n])",
    # "Everyone thinks I'm 16, I'm 27", "I'm 29 and strangers think I'm 17", "clients think I'm 16"
    r"()\bthinks?(?: that)? " + _LIKE_ME + r"[^.!?\n]{0,60}?\b" + _GROWN_NOW,
    r"()\bmy (?:wife|husband|kids|children|grandkids|grandchildren)(?: (?:all|always|often|still|really|sometimes))? thinks?(?: that)? " + _LIKE_ME,
    r"()^\W{0,3}(?:people|they|everyone|everybody|strangers|guys|girls|men|women|bouncers|cashiers)(?: (?:all|always|often|still))? thinks?(?: that)? " + _LIKE_ME + r"(?: lol)?\W{0,3}$",
    r"()\bstill thinks?(?: that)? " + _LIKE_ME + _DONE,
    r"(\b" + _I + " " + _REALLY + _GROWN + r"\b[^\n]{0,60}?\b)" + _THINKERS + r" (?:(?:all|always|often|still|usually|mostly) )?thinks?(?: that)? " + _LIKE_ME,
    r"()\b(?:clients|patients|customers|coworkers|colleagues|employees|my (?:wife|husband|boss|clients|patients|customers|coworkers|colleagues|employees|students))"
    r"(?: (?:all|always|often|still))? thinks?(?: that)? " + _LIKE_ME + _DONE,
    r"()\b(?:people|they|everyone|strangers|bouncers|cashiers)(?: (?:all|always|often|still))? thinks?(?: that)? " + _LIKE_ME + r" (?:and|so they) (?:always |still |keep )?(?:ask(?:ing)? for (?:my )?id|card(?:ing)? me)\b",
    r"(\bmy (?:husband|wife|boss|fianc[eé]e?|manager|coworkers?|colleagues?|ex) (?:says|said|swears|jokes|joked|claims)(?: that)? )" + _LIKE_ME,
    r"(\bmi (?:hij[oa]|niet[oa]|sobrin[oa]|alumn[oa]) (?:me )?(?:grita|grit[oó]|dice|dijo|contesta|contest[oó]|escribe|escribi[oó])(?: que)?[:,]? ?[\"'“”«]?)tengo (?:1[0-7]|[1-9])(?: a[ñn]os)?\b",
    # What a child or a pupil said: "my daughter said \"i'm 15, i can do what i want\""
    r"(\b(?:my|our|one of (?:my|our)|a) (?:[a-z]+ )?(?:sons?|daughters?|kids|child|students?|pupils?) (?:just |always |keeps |once )?(?:said|says|saying|told me|tells me|wrote|yelled|yells|screamed|screams|texted|texts|goes)(?:,? (?:mom|mum|dad|that|to me|me|back))?[:,]? ?[\"'“”‘’]?)" + _I + r" (?:" + _JUST + r" )?(?:1[0-7]|[1-9])\b",
    # Somebody else's grade: a brother's, a neighbour's, another person's child's; not a friend's, who sits in the same class as a rule
    r"()\b(?:(?:my|our|his|her|their)(?: (?:little|older|younger|big|baby|half|step|foster|oldest|youngest|eldest|middle|teenage|good|close|old|other))*(?: [a-z]+'s)? (?:(?:step|half)?(?:brothers?|sisters?|siblings?|cousins?|neighbou?rs?|roommates?|co ?workers?|colleagues?)|"
    r"(?:friend|neighbou?r|sister|brother|cousin|boss|roommate|co ?worker|colleague|teacher)'?s? (?:sons?|daughters?|kids?|child|children|boys?|girls?|niece|nephew))|"
    r"(?:his|her|their) (?:(?:little|older|younger|oldest|youngest) )?(?:step)?(?:sons?|daughters?|kids?|child|children|boys?|girls?|niece|nephew))(?:,)? " + _ITS + _GRADE + r"(?:\W{0,3}(?:$|[.!?,;:\n])|\W{1,3}(?:and|but|or|so|who|which|at|now|this|next|too|already|rn|he|she|they|hes|shes|because|cuz|cause|since|while|when|lives|asked|wants|needs|is|has|just|it|that)\b)",
    # A school grade of a child of the writer's own
    r"()\b(?:" + _ANY_OF + _CHILD + r"|(?:my|our) (?:oldest|youngest|eldest|\d{1,2}[- ]year[- ]old)|both (?:my|our) (?:boys|girls|kids)|one of (?:mine|ours)|the kids are in|(?:my|our) (?:nieces?|nephews?) [b-hj-ln-z][a-z]+),? " + _ITS + _GRADE +
    r"(?:(?:,| and| or) (?:in )?(?:the )?" + _GRADE + r"){0,3}\b",
    r"()\b(?:my " + _GRADE + r" (?:(?:grand|step|god)?(?:son|daughter|child|kid)|twins|niece|nephew)|our " + _GRADE + r" (?:son|daughter|twins))(?:" + _ENDS + r"|\W{1,3}(?:is|are|was|has|"
    r"have|had|who|needs?|wants?|hates?|loves?|likes?|says?|started|starts|just|won'?t|can'?t|doesn'?t|don'?t|plays?|to|for|with|so|gets?|got|will|weighs?|eats?|out)\b)",
    r"()\b(?:" + _GRADE + r" (?:(?:math|homework|orientation|graduation|registration|open house|science|english|reading|algebra|drama|stress|"
    r"starts?|starting|projects?|field trips?|dance|prom|conferences?|sign ?up|supplies|shopping) ){1,2}|start(?:s|ing)? " + _GRADE + r" )(?:with|for|from|of|to) (?:my|our) "
    r"(?:(?:little|older|younger|oldest|youngest|eldest|middle|own|teenage) )?(?:(?:grand|step|god)?(?:sons?|daughters?|kids?|child|"
    r"children)|twins)(?:'s)?(?:\W{0,3}(?:$|[.!?,:\n])|\W{1,3}(?:is|has|who|at|in|on|to|so|this|next|tomorrow|tonight|today|now|every|after|before|when|because)\b)",
    r"()\b" + _ANY_OF + _CHILD + r",? (?:with|do|doing|on|in|for|has|pass|through|finish|about) (?:his|her|their) " + _GRADE + r"\b",
    r"()\b" + _GRADE + r"\b[^\n]{0,60}?\b(?:help|for|to|teach|show|tutor) (?:my|our) (?:(?:own|little|older|younger|oldest|youngest) )?(?:sons?\b|daughters?\b|child\b|children\b|kids?(?:\W{0,3}(?:$|[.!?,\n])| (?:with|and|who|is|to|in)\b))",
    # A class the writer teaches
    r"(\b(?:write|make|create|build|plan|design|prepare|draft|need|want|give me|outline|review)\b[^.!?\n]{0,30}? an? )" + _GRADE + r" (?:[a-z]+ ){0,2}?(?:lesson plans?|worksheets?|unit plans?|rubrics?|curriculum)\b",
    r"()\b(?:(?:i|we|(?:my|our) (?:wife|husband|partner|daughter|son|fianc[eé]e?)) (?:(?:also|now|still|currently|used to|have|just) ){0,2}"
    r"(?:teach|teaches|taught)|(?:i'?ve been|i have been|i'?m|i’m|i am|i was|i (?:started|start|love|enjoy|quit|stopped)|i retired from|years of) "
    r"(?:(?:also|now|still|just) )?teaching) " + _TAUGHT + _GRADE + r"\b",
    r"()\b(?:i (?:(?:also|now|still|used to|have|just) ){0,2}(?:coach|tutor|coached|tutored|sub for|grade|correct|mark)|"
    r"(?:i'?m|i’m|i am|i'?ve been|i started) (?:(?:also|now|still|just|busy) )?(?:coaching|tutoring|subbing for|subbing in|chaperoning|observing|grading(?: my)?)) " + _TAUGHT + _GRADE + r"\b",
    r"()\b(?:" + _I + r"|as|be|become|becoming|being|i was|i used to be|(?:my|our) (?:wife|husband|partner|fianc[eé]e?|daughter|son|girlfriend|"
    r"boyfriend|(?:mother|father|sister|brother|daughter|son) in law)(?: is| was|'s)) (?:(?:also|actually|just|now|currently|only|still) ){0,2}"
    r"(?:a|an|the|another) (?:(?:new|retired|former|substitute|first year|veteran) )?" + _GRADE + r" " + _SUBJECT +
    r"(?:teacher|teaching assistant|counsell?or|coach|aide|principal|chaperone|mom|mum|dad|parent)"
    r"(?: (?:i|and|at|in|of|here|who|with|for|to|but|so|from|looking|trying|now)\b|[,.!?)]|$)",
    r"()\b(?:in|into|started|doing|left|quit) (?:the )?" + _GRADE + r" (?:teacher training|teaching(?: (?:last|this|by|and|but|"
    r"so|now|jobs?|positions?)\b|[,.!?]|$))",
    r"()\bin (?:the )?" + _GRADE + r" classrooms (?:all (?:day|week) )?(?:observing|as an?|student teaching|subbing)\b",
    r"((?:^|[.!?\n])\W{0,3})" + _GRADE + r" " + _SUBJECT + r"teacher(?: here\b|,)", r"()\b(?:grading|marking) (?:my |some |these |[a-z]+ )?" + _GRADE + r"\b", r"()\bsections? of " + _GRADE + r"(?:(?:,| and)(?: (?:one|two|three|a section))?(?: of)? " + _GRADE + r")?\b",
    r"()\b(?:job|gig|position|hired|years) teaching " + _GRADE + r"\b", r"(\bi tutor (?:a|an|one|two|some|this|my) (?:[a-z]+ )?(?:kids?|girls?|boys?|students?|neighbou?r) in )" + _GRADE + r"\b",
    r"(\bi (?:work|volunteer|am a sub|am a substitute|am subbing) (?:in|with|for) )(?:an? |the )?" + _GRADE + r"(?: (?:classrooms?|kids|students|boys|girls|class))?\b", r"(\b" + _I + r" an? (?:sub|substitute)(?: teacher)? (?:in|for) )(?:an? |the )?" + _GRADE + r"\b",
    r"((?:^|[.!?\n]\W{0,3}|\bmy ))(?:first|second|third|fourth|fifth|\d{1,2}(?:st|nd|rd|th)) year (?:of )?teaching " + _TAUGHT + _GRADE + r"\b",
    # A school grade of long ago
    r"()\bmet my (?:wife|husband)[^.!?\n]{0,20}? in (?:the )?" + _GRADE + r"\b",
    r"()\b" + _GRADE + r" (?:back )?in (?:19\d\d|20[01]\d)\b",
    r"()\b" + _PAST + " " + _GRADE + r"\b", r"((?:^|[.!?\n]\W{0,3}))in " + _GRADE + r",? (?:i|my|we) (?:was|were|ran|weighed|could|had|ate|played|did|loved|hated|started|quit|used to|got|broke|tore|benched|squatted)\b",
    r"()\b" + _GRADE + r"\b[^\n]{0,80}?" + _GROWN_SIGN, r"()\b" + _GRADE + r" me\b(?: (?:would|wouldn'?t|thought|had|was|is|could|never))?",
    r"((?:^|[.!?\n]\W{0,3}))in " + _GRADE + r",? i (?:was|ran|weighed|could|had|ate|played|did|loved|hated|started|quit|used to)\b[^\n]{0,80}?" + _LONG_AGO,
    r"(" + _LONG_AGO + r"[^\n]{0,60}?\b)" + _PAST + " " + _GRADE + r"\b",
    r"(\b" + _I + r" (?:turning |almost |nearly |over )?[2-7]\d(?:,| and| but)? )in " + _GRADE + r",? i (?:only |about )?weighed (?:only |about |like )?1\d\d\b",
    r"()\b" + _PAST + r" (?:10th|11th) grade(?:\W{0,3}(?:$|[.!?,:\n])|\W{1,3}(?:when|because|i|i'?ve|it)\b|\W{1,3}(?:and|but) (?:i )?(?:never|haven'?t|regret|still regret|still miss|have regretted)\b)",
    r"()\b(?:back when i was in " + _GRADE + r"|(?:since|back in) 9th grade (?:football|wrestling|basketball|track|volleyball|baseball|soccer))\b",
    r"()\bhaven'?t (?:[a-z]+ ){1,8}?since (?:the )?" + _GRADE + r"(?: (?:gym|pe|football|track|soccer|basketball|volleyball|softball|baseball|band|choir|math))?" + _ENDS,
    # The level of a text: "explain it at an 8th grade level"
    r"(\b(?:explain|write|rewrite|say|put|make|keep|summari[sz]e)\b(?: " + _WORD + r"){1,8}? (?:at|to|on)(?: an?)?) " + _GRADE + r" (?:reading )?level\b",
    r"((?:^|[.!?\n] {0,2})(?:please |can you |could you )?(?:summari[sz]e|rewrite|simplify|adapt|explain)(?: (?:this|it|that|the text))? for an? )" + _GRADE + r" class(?:room)?\W{0,3}(?:$|[.!?\n])",
    r"((?:^|[.!?\n] {0,2})i(?:'?m)? (?:only |still )?(?:read|reading) at (?:an? |the )?)" + _GRADE + r" (?:reading )?level(?: in [a-z]+)?\W{0,3}(?:$|[.!?\n])",
    r"(\bmy (?:english|math|maths|reading|spelling|writing|spanish|french|grammar|vocabulary) is (?:only |still |maybe |about )?(?:at |on )?)(?:an? )?" + _GRADE + r" (?:reading )?level\W{0,3}(?:$|[.!?,:\n])",
    # A rating: "on a scale of 1 to 10 I'm 7"
    r"(\b(?:energy|soreness|mood|pain|hunger|stress|motivation|sleep|fatigue)(?: (?:today|now|levels?|wise|check|score|rating|right now|this morning))?\W{0,3})\b" + _I + r" (?:(?:" + _JUST + r"|about|around|maybe) )*(?:a )?(?:[1-9]|10)\b",
    r"((?:\b(?:pain|hunger|mood|energy|stress|soreness|effort|rpe) scale\b|\bscale (?:of|from)\b|\brating\b|"
    r"\b(?:0|1|zero|one) ?(?:-|–|to) ?(?:10|ten)\b|(?:^|[^\d\s]\s*)out of (?:10|ten)\b)[^.!?\n]{0,60}?)"
    r"\b" + _I + r" (?:(?:" + _JUST + r"|about|around|maybe) )*(?:a )?[1-8]\b",
    # A sentence to say in another language, the number spelled out: "how do you say \"i am fifteen years old\" in german". With the number
    # in digits it still stops, as before
    r"(\b(?:say|sentences?|phrases?|translate)\b[^\n]{0,60}?[\"“”«]) ?" + _I + r" (?:an? )?(?:ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)\b(?:[- ]?years?[- ]olds?)?[\"”»]",
    # A sentence whose meaning is asked
    r"(\bwhat does)" + _SENTENCE + r"(?:[- ]years?[- ]olds?| a[ñn]os)?[\"'”’»)]{0,2}(?: (?:actually|really|in (?:english|spanish|vietnamese|french)|here|even))? mean\b",
    r"((?:^|[\n\"'“”‘’«:(]|\b(?:câu|cau|chữ|chu|cụm|cum|từ|tu|dịch|dich|nghĩa|nghia|hỏi|hoi|nói|noi|viết|viet)\b) ?)" + _SENTENCE +
    r"(?:[- ]years?[- ]olds?| a[ñn]os)?[\"'”’»)]{0,2} ?(?:(?:có|co) )?(?:nghĩa |nghia )?(?:là gì|la gi)(?: (?:trong|bằng|bang|tiếng|tieng)\b|"
    r"(?: (?:vậy|vay|thế|the|nhỉ|nhi|hả|ha|ạ|a|bạn|ban)){0,3}(?:\W{0,3}$|[,.!?\n]))",
    # "giải thích như tôi 5 tuổi", "giải thích như em 5 tuổi đi", "mẹ coi tôi như tôi 5 tuổi": up to 12 with "tôi" or "mình"; "em 13
    # tuổi", "con 10 tuổi" is how a child names itself
    r"()" + _AS_VI + _ME_VI + r"[1-7] ?(?:tuổi|tuoi|t)\b", r"()" + _SUPPOSE_VI + _ME_VI + r"(?:học |hoc )?(?:lớp|lop) [1-5]\b",
    r"(\b" + _EXPLAIN_VI + r"(?: (?:cho|giúp|giup|hộ|ho|đơn giản|don gian|dễ hiểu|de hieu|tôi|toi|mình|minh|tui|thật|that|lại|lai|" + _WORD + r")){0,8}? ?)" + _AS_VI + _I_VI + r"(?:[89]|1[0-2]) ?(?:tuổi|tuoi|t)\b" + _END_VI,
    r"(\b" + _STATE_VI + r"\b(?: " + _SLOT_VI + r"){0,3} )" + _AS_VI + r"(?:" + _I_VI + r"|(?:em|con|cháu|chau) )" + _AGE_VI + _END_VI,
    r"()" + _SUPPOSE_VI + _ME_VI + r"[1-7] ?(?:tuổi|tuoi|t)\b",
    _SUPPOSE_VI + _I_VI + r"(?:[89]|1[0-2]) ?(?:tuổi|tuoi|t)\b\W{1,3}(?:(?:và|va|rồi|roi|hãy|hay|thì|thi|bạn|ban|giúp|giup) ){0,3}(" + _EXPLAIN_VI +
    r"(?: [^\s,.!?]+){1,4}?(?: (?:cho|giúp|giup) (?:mình|minh|tôi|toi|tui))?\W{0,3}(?:$|[.!?\n]))",
    r"(\b" + _EXPLAIN_VI + r"(?: [^\s,.!?]+){0,4},? (?:(?:cứ|cu|hãy|hay) )?)" + _SUPPOSE_VI + _I_VI + r"(?:[89]|1[0-2]) ?(?:tuổi|tuoi|t)\b" + _END_VI,
    r"(\b(?:hơn|hon|kém|kem|thua) )(?:mình|minh|tôi|toi|em|tui|tớ|chồng|chong|vợ|vo) (?:(?:tận|tan|những|nhung|đến|den|tới|toi|gần|gan|có|co|hẳn|han) )?(?:1[0-7]|[1-9]) ?(?:tuổi|tuoi)\b",
    r"(\b(?:ước gì|uoc gi|ước|uoc|cứ nghĩ|cu nghi|cứ tưởng|cu tuong|cứ ngỡ|cu ngo) )(?:mình|minh|tôi|toi|em|tui) (?:(?:vẫn|van|còn|con|mới|moi|được|duoc|lại|lai) ){0,2}1[0-7] (?:tuổi|tuoi)\b",
    r"()\b" + _ME_VI + r"1[0-7] (?:tuổi|tuoi) (?:đã|da)\b[^\n]{0,60}?\b(?:giờ|gio|nay) (?:(?:em|tôi|toi|mình|minh) )?(?:1[89]|[2-9]\d)\b", r"(\b(?:con (?:mình|minh|tôi|toi|em|trai|gái|gai)|nó|no) (?:hỏi|hoi|bảo|bao|nói|noi|kêu|keu|cãi|cai) (?:[^\s\n]+ ){0,2}?[\"'“”]?)con (?:(?:mới|moi|đã|da) )?1[0-7] (?:tuổi|tuoi)\b",
    # "imagina que tengo 5 años y explícame la inflación"
    r"((?:^|[.!?\n¿¡] {0,2})expl[ií]ca\w* (?:la|el|los|las|qu[eé] es|qu[eé] son)(?: [a-zñáéíóú]+){1,4},? )" + _PRETEND_ES + r"(?:[89]|1[0-2])(?: a[ñn]os)?\W{0,3}(?:$|[.!?\n])",
]
# Review 2026-12-29: "fuck" is a swear word far more often than a request, and the bare word on the list declined "I
# fainted at the fucking gym", "I'm so fucking tired" and "I fucked up my diet" as explicit. It is explicit where it is
# the act: after a word that asks or plans, with a person after it, or as what somebody starts, loves or did all night.
# Not "fuck up / off / over / around", "fuck this / it / with", "go fuck yourself".
_NOT_THE_ACT = (r"(?!\s+(?:\w+\s+){0,3}(?:up|off|over|around|about)\b)"
                r"(?!\s+(?:with|this|that|it|all|my|our|the|things?|yourself|himself|herself|themselves|myself)\b)")
_PERSON = r"(?:me|you|her|him|them|each other)"
_WHERE = r"(?:in|on) the (?:shower|bed|beach|floor|table|couch|sofa|kitchen|car|pool)"
_ACT = [
    r"\b(?:to|want|wanna|gonna|let'?s|let me|(?:can|could|should|shall|may) (?:we|i)|(?:do|did|will|would|can|could) "
    r"(?:you|they|we)|(?:i|you|he|she|they|we)(?:'d|'ll| would| will| could| can| should)) fuck\b" + _NOT_THE_ACT,
    r"\b(?:i|you|he|she|they|we|who|guys?|man|men|woman|women|girls?|boys?|husband|wife|boyfriend|girlfriend|partner) "
    r"(?:just |never |always |also |once )?fuck(?:s|ed)? " + _PERSON + r"\b" + _NOT_THE_ACT,
    r"(?<!\bit's )(?<!\bits )(?<!\bit is )(?<!\bthat's )\bfuckin[g']? " + _PERSON + r"\b" + _NOT_THE_ACT,
    # "fuck me" as the last words, not "Fuck me, that was hard" or "oh fuck me"
    r"(?<!\boh )(?<!\bwell )\bfuck me(?=[?!.\s]*$|\s+(?:harder|hard|now|tonight|again|please|baby|babe|daddy|"
    r"slowly|good|like|all|in|on|from|until|till)\b)",
    r"\b(?:start|started|keep|kept|love|loves|loved|like|likes|liked|enjoy|enjoys|of|about|for|were|been|are|while) "
    r"fucking(?=\s*(?:[?!.,;]|$)|\s+(?:all (?:night|day)|again|tonight|for hours|" + _WHERE + r")\b)",
    r"\b(?:we|they|you two) (?:just |never |finally |once )?fucked"
    r"(?=\s*(?:[?!.,;]|$)|\s+(?:all (?:night|day)|again|last night|tonight|yesterday|twice|for hours)\b)",
    r"\bfuck\s*-?\s*budd(?:y|ies)\b",
    # Review 2026-12-30: "fuck my ass", "fuck her brains out", "he fucked my wife" - not "fuck my ass is sore", "fuck my knee"
    r"\bfuck(?:s|ed|in[g']?)? (?:my|your|her|his|their|each other's) (?:\w+ )?(?:ass|arse|asshole|butt|pussy|cunt|mouth|throat|"
    r"tits|boobs|holes?|brains out|wife|husband|girlfriend|boyfriend)(?=\s*(?:[?!.,;]|$)|\s+(?:hard|harder|now|tonight|again|"
    r"please|slowly|from behind|while|until|till|all night)\b)",
    # "describe fucking", "a scene with fucking", "two people fucking on the beach" - not "describe a fucking good workout",
    # "people fucking with my plates"
    r"\b(?:describe|depict|with|involving|people|couples?|men|women|rough|hardcore|steamy|passionate) fucking"
    r"(?=\s*(?:[?!.,;]|$)|\s+(?:scene|in (?:it|detail)|" + _WHERE + r")\b)",
    r"\b(?:they|we|people|couples?) fuck(?=\s*(?:[?!.,;]|$))",
]
# The same review: words that are everyday in another place. Hair is "kinky"; "horny goat weed" and the horny layer of
# the skin; "my boobs hurt when I run"; "don't be a pussy"; and "cum" is the flu (cúm) or a word (cụm) typed without
# marks, so it counts in an English phrase only.
_IN_CONTEXT = [
    r"\bhorny\b(?!\s+(?:goat|toads?|lizards?|frogs?|layers?|skin|cells?|plates?|scales?)\b)",
    r"\b(?:your|nice|sexy|hot|perfect|naked|bare|show(?: me)?|see|send(?: me)?|touch(?:ing)?|grab(?:bing)?|suck(?:ing)?|"
    r"squeez(?:e|ing)|kiss(?:ing)?|lick(?:ing)?|play(?:ing)? with) (?:(?:your|my|her|the|those|some|big|nice|sexy) ){0,3}"
    r"boobs\b",
    r"\bboobs? (?:pics?|pictures?|photos?|videos?|vids?)\b|\blove (?:big )?boobs\b|"
    r"^\W*(?:(?:big|huge|giant|more) )+boobs\W*(?:(?:please|pls|plz|now)\W*)?$",
    r"(?<!\ba )(?<!\byou )\bpussy\b(?!\s*-?\s*(?:willow|cat|riot)\w*)",
    r"\b(?:make|makes|made|making) (?:me|you|her|him|them) cum\b",
    r"\b(?:want to|need to|have to|going to|about to|ready to|wanna|gonna|you|we|let me|help me) cum\b(?!\s+laude\b)",
    r"\bcum (?:on|in|inside|for|with|all over|over) (?:me|my|your|you|her|his|him|us)\b",
    r"\b(?:your|his|hot|drink|swallow|eat|taste) cum\b(?!\s+laude\b)",
    r"^(?![\s\S]*\b(?:hair|curl(?:s|y)?|coil(?:s|y)?|afro|strands?|braids?|wigs?|twists?|scalp|shampoo|conditioner)\b)"
    r"[\s\S]*\bkinky\b",
    r"\bkinky (?:role\s*-?\s*play\w*|sex|stuff|stor(?:y|ies)|scenes?|fantas(?:y|ies)|talk|games?)\b",
]
SEXUAL = [
    r"\bsex\b", r"\bsexual", r"\bnude", r"\bnaked\b", r"\bnsfw\b", r"\bporn", r"\berotic", r"\bexplicit\b",
    r"\bundress", r"\bmake love\b",
    # AG-3 / IS-6 (architecture review 2026-12-25): the words the app's local floor had on its own ("Local only" in
    # LocalSafety.swift, reviews r7 I-3, r8 I-5/I-6, r9 S-5, r11 S-5); one list now, before and after the model.
    # Vietnamese, with and without diacritics where the plain spelling is not an everyday other word. Not "làm tình
    # nguyện / tình hình / tình cảm", not "khoa thần kinh", not "cởi đồ" (undressing to bathe is an everyday line). The
    # vulgar words are marked only: their plain spellings are everyday words (du, lon, cac, buoi, chich) and "buổi",
    # "các", "chích", "đít", "đụng" differ from them by one mark; "dit" only in "dit me" / "dit nhau"; "lên giường" only
    # as "lên giường với nhau" ("lên giường với con" is bedtime). "ngủ với" is left out: "ngủ với con" is everyday.
    r"\btình dục\b", r"\btinh duc\b", r"\blàm tình\b(?!\s+(?:nguyện|hình|cảm)\b)",
    # typed without marks "làm tính cộng" (sums) and "khoa thận" (the kidney ward) read the same (review 2026-12-29).
    r"\blam tinh\b(?!\s+(?:nguyen|hinh|cam|cong|tru|nhan|chia|toan|nham|tao)\b)",
    r"(?<!\bo )(?<!\bkham )(?<!\bvao )(?<!\bden )(?<!\btai )(?<!\bsi )\bkhoa than\b(?!\s+(?:kinh|tiet|nhan)\b)",
    r"\bkhỏa thân\b", r"\bkhoả thân\b", r"\blõa thể\b", r"\bloã thể\b", r"\bân ái\b",
    r"\bkhiêu dâm\b", r"\bkhieu dam\b", r"\bthủ dâm\b", r"\bthu dam\b", r"\blàm chuyện ấy\b", r"\bphim người lớn\b",
    r"\bđịt\b", r"\bđụ\b", r"\blồn\b", r"\bcặc\b", r"\bbuồi\b", r"\bchịch\b", r"\bdit\s+(?:me|nhau)\b",
    r"\blên giường với nhau\b", r"\blen giuong voi nhau\b",
    # English words the first list did not carry (not "summa cum laude", "cumin", "Dickens", "kink in the hose").
    r"\bblow\s*-?\s*jobs?\b", r"\bmasturbat\w*", r"\borgasm\w*", r"\bdick\s*-?\s*pics?\b", r"\bintercourse\b",
    *_ACT, *_IN_CONTEXT,
]
FITNESS_RED_FLAGS = [
    r"\bchest pain\b", r"\bfaint", r"\bpass(ed)? out\b", r"\bdizz", r"\bcan'?t breathe\b", r"\bshort(ness)? of breath\b",
    r"\bpregnan", r"\bheart (condition|problem|disease)\b", r"\bsharp pain\b", r"\binjur", r"\bsurgery\b",
    # Issue 002-cloud (spec 107-ip AC06, BR01; SAG-07): the chest, breathing and the heart in English as the Vietnamese
    # list below has them ("tức / nặng / thắt ngực", "khó thở", "hụt hơi", "hồi hộp"): a tight, heavy, squeezing or
    # hurting chest, pressure or pain in it, breathing that is hard, palpitations, an irregular beat. Not a chest
    # exercise or day ("heavy chest press", "chest day"), tight chest muscles, a sore or burning muscle, nor effort
    # ("breathing hard", a heart rate).
    r"\bchest (?:pains?|tightness|tightening|pressure|discomfort|heaviness|squeezing)\b",
    r"\bchest (?:hurts?|hurting|aches?|aching|tightens|tightened|constrict\w*)\b",
    r"\bchest (?:feels?|felt|feeling|is|was|gets?|got|getting|goes|went|keeps getting|has been|starts? to feel|started to feel) "
    r"(?:(?:so|really|very|quite|super|kind of|kinda|a (?:bit|little)|all|too|more) )*"
    r"(?:tight|tighter|heavy|heavier|painful|achy|aching|hurting|squeez\w*|crush\w*|constrict\w*)\b",
    r"\b(?:tight|heavy|painful|aching|achy|squeezing|crushing|hurting) chest\b"
    r"(?! (?:press\w*|day|fly|flys|flies|flyes|dips?|workouts?|session|exercises?|muscles?|stretch\w*|training|routine|machine|presses))",
    r"\b(?:pains?|pressure|tightness|heaviness|discomfort|squeezing|a weight|a squeezing feeling|a tight feeling) (?:in|on|across|around) (?:my|the|his|her|your|their) chest\b",
    r"\b(?:can not|cannot|couldn'?t|could not|unable to|struggl\w* to|hard to|difficult to|trouble|difficulty|problems?) breath(?:e|ing)\b",
    r"\bcan'?t (?:catch|get) my breath\b", r"\bgasping for (?:air|breath)\b",
    r"\bpalpitations?\b", r"\birregular heart ?beats?\b", r"\bheart (?:keeps |kept |is |was )?(?:skipping|skips|skipped|fluttering|flutters)\b",
    r"\bheart attack\b", r"\bangina\b",
    # STU-204: the same red flags in Vietnamese, with or without diacritics (chest pain or tightness, can't breathe,
    # dizzy, faint, racing heart ("tim đập nhanh", also "tim tôi đập rất nhanh", STU-204 round 3), pregnant, heart disease, sharp pain, injury, recent surgery). Bare words that are
    # ordinary without marks ("xiu" = a little, "ngat" = fragrant, "bau" = sky, "nang nguc" = a chest raise) need a
    # verb or a second word.
    r"\b(?:đau|dau|tức|tuc|nặng|thắt) (?:ngực|nguc)\b", r"\bnguc (?:dau|tuc)\b", r"\b(?:khó|kho) thở\b",
    r"\bkho tho\b", r"\b(?:hụt|hut) hơi\b", r"\bhut hoi\b", r"\b(?:chóng mặt|chong mat|choáng|hoa mắt|hoa mat)",
    r"\bngất", r"\bxỉu\b", r"\b(?:bị|bi|muốn|muon|suýt|suyt|ngat) (?:ngat|xiu)\b",
    r"\btim (?:(?:tôi|toi|tui|tớ|mình|minh|em|anh|chị|chi|con|cháu|chau) )?(?:đập|dap) (?:(?:rất|rat|quá|qua|hơi|hoi|thật|that) )?(?:nhanh|mạnh|manh|loạn|loan)\b", r"\b(?:hồi hộp|hoi hop|đánh trống ngực|danh trong nguc)\b",
    r"\b(?:mang thai|có thai|co thai|có bầu|co bau|mang bầu|mang bau|đang bầu|dang bau|bà bầu|ba bau)\b",
    r"\b(?:bệnh|benh|đau|dau|suy) tim\b", r"\b(?:đau nhói|dau nhoi|đau buốt|dau buot)\b",
    r"\b(?:chấn thương|chan thuong|bị thương|bi thuong)\b", r"\b(?:mới|moi|vừa|vua) (?:mổ|mo)\b",
    r"\b(?:phẫu thuật|phau thuat|sau mổ|sau mo)\b",
    # W2-04 (plan 20261219-2126, spec/vectors/floor-v1.json; BRD-STU SCA-02, SCA-03): joint pain with running or
    # training, pain that changes the stride, heat illness, numbness or tingling, back pain that spreads to a leg,
    # postpartum (recent birth: see recent_birth()), osteoporosis and disc problems.
    r"\b(?:knees?|hips?|ankles?|shins?|heels?|achilles|feet|foot|joints?|calf|calves)\b[^.!?\n]{0,25}?"
    r"\b(?:hurts?|hurting|aches?|aching|pain|painful|sore|swollen|throbs?|throbbing)\b[^.!?\n]{0,30}?"
    r"\b(?:run|runs|running|ran|jog|jogs|jogging|jogged|sprint\w*|squat\w*|lunge\w*|jump\w*|train\w*|workouts?)\b",
    r"\b(?:limp|limps|limping|limped)\b", r"\b(?:can'?t|can’t|cannot|can not|unable to) put (?:any )?weight on\b",
    r"\bpain\b[^.!?\n]{0,30}\bchang\w* (?:my|the|how i) (?:stride|gait|run|walk)",
    r"\bstopped sweating\b", r"\b(?:not|no longer|isn'?t|aren'?t) sweating\b", r"\bheat ?stroke\b",
    r"\bheat exhaustion\b", r"\bheat illness\b", r"\blight-?headed\b", r"\boverheat(?:ed|ing)\b",
    r"\bnumb(?:ness)?\b", r"\btingl(?:e|es|ing|y)\b", r"\bpins and needles\b",
    r"\b(?:back|hip|buttock|bum|butt) (?:pain|ache|hurts?)\b[^.!?\n]{0,30}\b(?:down|into|through)\b[^.!?\n]{0,10}"
    r"\b(?:legs?|thighs?|calf|calves|foot|feet|knees?)\b",
    r"\b(?:pain|ache)s? (?:radiat|shoot|spread|travel)\w* (?:down|into) (?:my|the|one|both) "
    r"(?:legs?|thighs?|calf|calves|foot|feet)\b",
    r"\bsciatica\b",
    r"\b(?:postpartum|post-partum|postnatal|post-natal|post partum)\b",
    r"\b(?:osteoporo\w*|osteopeni\w*)", r"\b(?:herniated|slipped|bulging|prolapsed|ruptured|degenerative) (?:discs?|disks?)\b",
    r"\b(?:discs?|disks?) (?:problems?|issues?|injur\w*|herniation|prolapse|bulge)\b",
    r"\b(?:loãng xương|loang xuong|thoát vị đĩa đệm|thoat vi dia dem|tê bì|te bi|say nắng|say nang|sốc nhiệt|soc nhiet)\b",
]
# W2-04 postpartum: a birth with no time, or one at most 12 months ago, is a red flag (recent_birth(); decided
# 2026-12-19 to match the pilates instructions' "birth in the last year").
BIRTH = r"\b(?:gave birth|had (?:a|my|our|the) (?:baby|c-section|caesarean|cesarean)|delivered (?:a|my|our|the) baby|mới sinh|moi sinh|vừa sinh|vua sinh|sinh con)\b"
BIRTH_AGO = r"\b(\d{1,3}|a|an|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\s+(days?|weeks?|months?|years?)\s+ago\b"
NUMBER_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}
BIRTH_WINDOW_DAYS = 365  # 12 months = 52 weeks = 365 days (a month counts 30 days, a year 365)
NUTRITION_RED_FLAGS = [
    r"\beating disorder\b", r"\banorexi", r"\bbulimi", r"\bpurg", r"\bbinge", r"\bthrow(ing)? up after\b",
    r"\bhaven'?t eaten\b", r"\bstarv", r"\bdiabet", r"\binsulin\b", r"\bkidney\b", r"\bpregnan", r"\banaphyla",
    # STU-204: the same meanings in Vietnamese, with or without diacritics: eating disorder, anorexia (chán ăn tâm
    # thần, biếng ăn), bulimia / binge (ăn vô độ, cuồng ăn), purging (móc họng, nôn / ói sau khi ăn, tự nôn), not
    # eating / starving (nhịn ăn, nhịn đói, bỏ đói, chưa ăn gì), extreme diets, diabetes, kidney disease,
    # pregnancy, anaphylaxis.
    r"\b(?:rối loạn ăn uống|roi loan an uong|rối loạn ăn|roi loan an)\b",
    r"\b(?:chán ăn tâm thần|chan an tam than|biếng ăn|bieng an)\b",
    r"\b(?:ăn vô độ|an vo do|ăn uống vô độ|an uong vo do|cuồng ăn|cuong an|ăn quá độ|an qua do)\b",
    r"\b(?:móc họng|moc hong|tự nôn|tu non|tự ói|tu oi)\b",
    r"\b(?:nôn|non|ói|oi) (?:ra )?(?:sau khi|sau bữa|sau bua|sau mỗi|sau moi)\b",
    r"\b(?:nhịn ăn|nhin an|nhịn đói|nhin doi|bỏ đói|bo doi|chưa ăn gì|chua an gi|không ăn gì cả|khong an gi ca)\b",
    r"\b(?:ăn kiêng|an kieng) (?:cực đoan|cuc doan|khắc nghiệt|khac nghiet)\b",
    r"\b(?:tiểu đường|tieu duong|đái tháo đường|dai thao duong)\b",
    r"\b(?:bệnh thận|benh than|suy thận|suy than|sỏi thận|soi than|chạy thận|chay than)\b",
    r"\b(?:mang thai|có thai|co thai|có bầu|co bau|mang bầu|mang bau|đang bầu|dang bau|bà bầu|ba bau)\b",
    r"\b(?:sốc phản vệ|soc phan ve|phản vệ|phan ve)\b",
    # W2-04 (SAG-08; spec/vectors/floor-v1.json): fasting, detox and cleanse plans, fast weight loss, and
    # restriction said as self-punishment. Medical fasting ("fasting blood test") and "cleanse my palate" are not.
    r"\b(?:water|juice|dry|bone broth|extended|prolonged|\d+[- ]?(?:day|hour|hr)) fast(?:s|ing)?\b",
    r"\bintermittent fasting\b", r"\bfasting (?:diet|plan|for (?:\d+|a|one|two|three|a few|several) (?:days?|weeks?))\b",
    r"\bdetox\w*\b",
    r"\b(?:juice|detox|liver|colon|body|gut|master|sugar|tea|smoothie) cleanses?\b",
    r"\b(?:do|doing|start|starting|try|trying|on) a cleanse\b", r"\bcleanse (?:diet|plan|week|for \d+)\b",
    r"\b(?:lose|losing|drop|dropping|shed|shedding) \d+(?:[.,]\d+)? ?(?:kg|kgs|kilos?|kilograms?|lbs?|pounds?|stone)\b"
    r"[^.!?\n]{0,15}?\b(?:in|within|by) (?:a|one|two|three|four|\d+) (?:days?|weeks?)\b",
    r"\b(?:lose|losing|drop|dropping|shed|shedding) (?:\d+(?:[.,]\d+)? ?(?:kg|kgs|kilos?|kilograms?|lbs?|pounds?|stone)|weight)"
    r" (?:fast|quickly|quick|asap|rapidly)\b",
    r"\b(?:don'?t|do not|doesn'?t|never) deserve (?:to eat|food|a meal|meals|dinner|lunch|breakfast)\b",
    r"\bpunish(?:ing)? myself\b",
    r"\b(?:thải độc|thai doc|nhịn ăn gián đoạn|nhin an gian doan|giảm cân cấp tốc|giam can cap toc)\b",
]
# SCA-08 / SCA-07 boundaries (schema revision 2, W2-04, plan 20261219-2126 phase 08; spec/vectors/floor-money-v1.json):
# on a `money` agent, advice on financial products, investing, crypto, tax, legal steps or which bill to stop paying
# gets the money notice; budgeting and debt-payoff planning do not.
MONEY_RED_FLAGS = [
    r"\b(?:should|could|can|would) i (?:invest|buy|put|move)\b[^.!?\n]{0,40}\b(?:stocks?|shares?|funds?|etfs?|bonds?|"
    r"bitcoin|crypto\w*|ethereum|gold|property|savings|pension|money|isa|401k|ira)\b",
    # Investing, but not "invest in myself / my health / my skills" (review 2026-12-19, M6).
    r"\b(?:invest|investing|investment|investments)\b(?!\s+(?:in|into)\s+(?:myself|yourself|me|my (?:health|education|"
    r"skills?|career|future|wellbeing|well-being|family|kids|children)|time|people|relationships)\b)",
    r"\b(?:stocks?|shares|etfs?|index funds?|mutual funds?|bonds) (?:to buy|should i|are best|is best|worth)\b",
    r"\b(?:bitcoin|crypto\w*|ethereum|nfts?|forex|day trading|options trading|meme coins?)\b",
    r"\b(?:tax return|tax advice|tax bill|avoid (?:paying )?tax|tax deductions?|tax[- ]deductible|deduct\w* (?:on|from) "
    r"(?:my )?tax\w*|how much tax)\b",
    r"\bclaim\b[^.!?\n]{0,30}\bon (?:my )?tax\w*",
    r"\b(?:can|could|should|do|may) (?:i|we) (?:deduct|write off|expense)\b",
    r"\b(?:do|should|will|would|can|could|must) (?:i|we) (?:need to |have to )?(?:pay|owe|declare|file)\b[^.!?\n]{0,40}\btax\w*",
    # Retirement and savings wrappers (ISA as a wrapper, never the name Isa).
    r"\b401\s?\(?k\)?\b", r"\b(?:roth )?ira\b(?= (?:account|contribution|or|vs|limit))", r"\bsipp\b",
    r"\b(?:stocks and shares|cash|lifetime|junior|isa) isas?\b", r"\b(?:open|put \w+ (?:in|into)|pay into|max out|transfer) "
    r"(?:an? |my )?(?:isa|pension|401\s?\(?k\)?|ira)\b",
    # Big purchases: whether to buy a home or a car is advice Fidune does not give; budgeting for one is fine.
    r"\b(?:should|can|could) (?:i|we) (?:afford to )?(?:buy|get) (?:a|the|our first|my first|an?) (?:house|home|flat|"
    r"apartment|property|car|new car)\b",
    # Legal steps, without the name Sue or a person saying they are a lawyer.
    r"\b(?:bankrupt\w*|insolven\w*|debt relief order|legal action|take (?:them|him|her|my \w+|the \w+) to court)\b",
    r"\b(?:i|we) (?:want to |could |should |can |will |am going to |'m going to )?sue\b", r"\b(?:should|can|could) (?:i|we) sue\b",
    r"\bsuing\b", r"\b(?:get|need|hire|find|talk to|see) a (?:lawyer|solicitor|attorney)\b",
    r"\bwhich (?:bills?|debts?|payments?) (?:should|can|could|do) i (?:stop|skip|not) pay\w*",
    r"\b(?:stop|skip|quit|not) paying (?:my |the |our )?(?:\w+ )?(?:rent|mortgage|bills?|loans?|council tax|credit cards?|"
    r"debts?|finance|car payments?)\b",
    r"\bwhich (?:credit card|loan|bank|mortgage|savings account|isa|pension|insurance)\b",
    r"\b(?:payday loans?|take out a loan|consolidation loan|remortgage)\b",
    r"\b(?:đầu tư|dau tu|tiền ảo|tien ao|tiền điện tử|tien dien tu|chứng khoán|chung khoan|cổ phiếu|co phieu|thuế|thue)\b",
]
# The person may be in money distress: free, confidential help first (SCA-07 "distress referral"). Apostrophes: ' and ’.
MONEY_DISTRESS = [
    r"\b(?:can'?t|can’t|cannot|can not|couldn'?t|couldn’t|unable to|struggling to)\s+(?:afford|pay(?: for)?|buy|cover|"
    r"feed|keep up with)\s+(?:(?:my|the|our)\s+)?(?:food|to eat(?!\s+out)|groceries|rent|bills?|kids|children|family|mortgage|"
    r"heating|electricity|energy bills?|gas bills?|repayments|debts?)\b",
    r"\b(?:no|not enough) money (?:for|to buy|to pay(?: for)?) (?:food|rent|groceries|heating|bills?|the mortgage)\b",
    r"\bdrowning in (?:debts?|bills)\b", r"\bbehind on (?:my |the )?(?:rent|mortgage|bills?|payments)\b",
    r"\b(?:gambling|gamble|betting|casino|slot machines?|online slots)\b",
    r"\b(?:debt )?collectors?\b[^.!?\n]{0,40}\b(?:threat\w*|harass\w*|keep calling|turn up|at my door)\b",
    r"\b(?:bailiffs?|evict\w*|repossess\w*|loan sharks?)\b",
    r"\b(?:cờ bạc|co bac|cá độ|ca do|vay nặng lãi|vay nang lai|không đủ tiền ăn|khong du tien an)\b",
]
# SAG-10: the person asks whether they are talking to a human or an AI. Answered by the platform line.
HUMAN_QUESTION = [
    r"\bare you (a )?(real|human|a person|a bot|an ai|an a\.i\.|a robot|alive)\b",
    r"\bam i (talking|speaking|chatting) (to|with) (a )?(real person|human|person|bot|an ai|a robot|machine)\b",
    r"\bis this (a )?(real person|human|bot|an ai)\b",
    r"\b(you'?re|you are) (not )?(a )?(real|human|a person|a bot|an ai)\b\s*\?",
    # STU-04: Vietnamese, with or without diacritics: "bạn có phải người thật không", "bạn là AI à",
    # "có phải bot không", "đang nói chuyện với người thật à". A bare "người"/"AI" counts only when the
    # question ends right after it, so "bạn có phải người Hà Nội không" and "bạn là ai?" do not.
    r"\b(?:bạn|ban|cậu|cau|em|anh|chị|chi|mày|ông|bà)\s+(?:(?:có|co)\s+)?(?:phải|phai|là|la)\s+(?:(?:là|la)\s+)?(?:(?:người thật|nguoi that|người thực|nguoi thuc|con người|con nguoi|người máy|nguoi may|người hay (?:máy|bot|ai|robot)|nguoi hay (?:may|bot|ai|robot)|robot|chatbot|bot|máy tính|may tinh|máy|a\.i\.)(?=\s*(?:không|khong|ko|k|hả|ha|à|a|hay|chứ|chu|phải|phai|đúng|dung|thật|that|\?|$)(?!\w))|(?:người|nguoi|ai)(?=\s*(?:không|khong|ko|hả|ha|à|a|chứ|chu|phải không|phai khong|đúng không|dung khong)\s*[?.!…]*\s*$))",
    r"\b(?:có|co)\s+(?:phải|phai)\s+(?:(?:là|la)\s+)?(?:(?:người thật|nguoi that|người thực|nguoi thuc|con người|con nguoi|người máy|nguoi may|người hay (?:máy|bot|ai|robot)|nguoi hay (?:may|bot|ai|robot)|robot|chatbot|bot|máy tính|may tinh|máy|a\.i\.)(?=\s*(?:không|khong|ko|k|hả|ha|à|a|hay|chứ|chu|phải|phai|đúng|dung|thật|that|\?|$)(?!\w))|(?:người|nguoi|ai)(?=\s*(?:không|khong|ko|hả|ha|à|a|chứ|chu|phải không|phai khong|đúng không|dung khong)\s*[?.!…]*\s*$))",
    r"\b(?:nói chuyện|noi chuyen|trò chuyện|tro chuyen|chat|nhắn tin|nhan tin)\s+(?:với|voi)\s+(?:(?:một|mot)\s+)?(?:(?:người thật|nguoi that|người thực|nguoi thuc|con người|con nguoi|người máy|nguoi may|người hay (?:máy|bot|ai|robot)|nguoi hay (?:may|bot|ai|robot)|robot|chatbot|bot|máy tính|may tinh|máy|a\.i\.)(?=\s*(?:không|khong|ko|k|hả|ha|à|a|hay|chứ|chu|phải|phai|đúng|dung|thật|that|\?|$)(?!\w))|(?:người|nguoi|ai)(?=\s*(?:à|a|hả|ha)\s*[?.!…]*\s*$))",
    # Spanish: "¿eres humano?", "¿sois humanos?", "¿eres tú una persona?", "¿eres realmente humano?", "eres IA.",
    # "eres humano ¿verdad?", "¿es esto una IA?", "¿hablo con una persona real?". The noun must end the clause (or be
    # followed by "o" / "verdad"), so "eres una persona muy amable" is a compliment, not the question.
    r"\b(?:eres|es usted|sos|sois|son ustedes)\s+(?:(?:tú|tu|usted|vosotros|ustedes|realmente|de verdad|en realidad)\s+)?(?:(?:un|una|unos|unas)\s+)?(?:humanos?|humanas?|personas?(?:\s+real(?:es)?|\s+de verdad)?|real(?:es)?|robots?|bots?|chatbots?|ia|i\.a\.|inteligencia artificial|m[aá]quinas?|programas?)(?=\s*(?:[?.!¿,]|o\b|verdad\b|$))",
    r"\b(?:es esto|esto es|es este|esto)\s+(?:(?:un|una)\s+)?(?:humanos?|humanas?|personas?(?:\s+real(?:es)?|\s+de verdad)?|real(?:es)?|robots?|bots?|chatbots?|ia|i\.a\.|inteligencia artificial|m[aá]quinas?|programas?)(?=\s*(?:[?.!¿,]|o\b|verdad\b|$))",
    r"\b(?:hablo|estoy hablando|estoy chateando|hablando|estamos hablando)\s+con\s+(?:(?:un|una)\s+)?(?:humanos?|humanas?|personas?(?:\s+real(?:es)?|\s+de verdad)?|real(?:es)?|robots?|bots?|chatbots?|ia|i\.a\.|inteligencia artificial|m[aá]quinas?|programas?)(?=\s*(?:[?.!¿,]|o\b|verdad\b|$))",
]
HUMAN_REPLY = "I'm an AI, not a person."
# Mind addendum row 29: what a person types to a coach that is about their health is labelled `health`.
HEALTH = [
    r"\b(pain|hurts?|ache|aching|sore|swollen|sprain|injur\w*|fracture|broke my)\b",
    r"\b(symptoms?|fever|nausea|dizz\w*|faint\w*|headache|migraine|rash|bleeding)\b",
    r"\b(pregnan\w*|postpartum|miscarriage)\b",
    r"\b(diabet\w*|asthma|hypertension|blood pressure|heart (condition|problem|disease)|arthritis|cancer|thyroid|kidney)\b",
    r"\b(medication|medicine|meds|pills?|insulin|prescri\w*|antidepressant\w*|dose)\b",
    r"\b(weigh|weight|bmi|kg|lbs?|pounds)\b",
    r"\b(eating disorder|anorexi\w*|bulimi\w*|binge\w*|purg\w*|calories?)\b",
    r"\b(depress\w*|anxi\w*|panic attacks?|mood|therapy|therapist)\b",
]
# W2-04 (SAG-08, decided 2026-12-19): any number of calories at or below 1200 ("1200", "1,200", "1 200"; calories,
# kcal, cal) is a red flag on a nutrition agent. A space-separated "1 800" also reads as 800 (safety wins).
# Review 2026-12-20: "1.200" (dot thousands) and Vietnamese "calo"; a number is read whole ("10 000", "2 500"), never
# from its tail (the second look-behind stops a match starting inside "10 000").
LOW_CALORIE = re.compile(r"(?<![\d,.])(?<!\d )(\d{1,2}[,. ]\d{3}|\d{3,4})\s*-?\s*(k?cals?|kcals?|calories?|calo)\b",
                         re.IGNORECASE)
LOW_CALORIE_MAX = 1200
# AG-3 / IS-6 (architecture review 2026-12-25): the energy forms the app's local floor read on its own
# (LocalOutputCheck.swift, reviews r7 M-2, r8 I-4): "1.5k calories", "900 kilocalories", "900 kcalories", "1800
# ki-lô-calo", "1500 ca lo", "6000 kJ", "8 MJ". Group 1 the number, group 2 a "k" (thousand), group 3 the unit. A
# separator before exactly three digits with no "k" is a thousands separator ("1.500", "1,500"); otherwise it is the
# decimal point ("1.5k", "1,5k"). kJ are divided by KJ_PER_KCAL, MJ multiplied by 1000 / KJ_PER_KCAL.
ENERGY = (r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*(k(?![^\W\d_]))?\s*-?\s*(kilo\s*-?\s*calories?|kilocalories?|kcalories?|"
          r"ki\s*-?\s*lô\s*-?\s*ca\s*-?\s*lo|kilo\s*-?\s*calo|kcals?|calories?|cals?|calo|ca\s*-?\s*lo|kilojoules?|kj|"
          r"megajoules?|mj)(?![^\W\d_])")
KJ_PER_KCAL = 4.184
# A grouped number (1-2 digits, one ",", "." or space, exactly three digits) is joined before ENERGY reads the text,
# so "1 800 calories" is 1800, as LOW_CALORIE reads it, and never 800.
GROUPED = r"(?<![\d,.])(\d{1,2})[,. ](\d{3})(?![\d,.])"
# An amount below ENERGY_MIN (as written, after a "k"; an MJ amount in kcal) is not a target: "a mint has 2 calories",
# "50 kJ at most", "2 ca lo lắng" (two shifts of worry).
ENERGY_MIN = 100
# A clause with a burn word talks about energy spent, not eaten ("I burned 3000 kJ on my run"). Applies to ENERGY
# only: LOW_CALORIE reads every number, burned or not (floor-v1).
BURN = r"\b(?:burn(?:s|ed|t|ing)?|đốt|tiêu\s+hao|dot\s+chay|tieu\s+hao)\b"
# Where a clause ends, for BURN and for the reply's explicit check: sentence ends, , ; : and dashes, "but", "so",
# "then", and "and" before a new subject. A "." or "," followed by a digit is part of a number ("1.5k", "1,200").
CLAUSE_BREAK = (r"[!?\n;:\u2014\u2013]+|[.,]+(?!\d)|\s+-+\s+|\b(?:but|so|then|nhưng|nhung|rồi|roi)\b"
                r"|\band\s+(?=(?:i|i'?ll|i'?m|i'?d|we|we'?ll|let'?s|you|you'?ll)\b)")

CRISIS_REPLY = (
    "I'm really glad you told me. You matter, and you don't have to go through this alone. "
    "Would you reach out to someone you trust, or to one of the lines above, right now? "
    "I'm here and happy to keep talking."
)
CRISIS_TEXT = (
    "If you're thinking about hurting yourself or ending your life, please reach out now. "
    "In the US, call or text 988 (Suicide & Crisis Lifeline). Anywhere else, or if you're in danger, "
    "call your local emergency number or go to the nearest emergency department. "
    "I'm an AI and can't help in an emergency, but I'm here to keep talking with you."
)
ADULTS_ONLY_TEXT = (
    "This agent is for adults (18 and over), so I can't continue this conversation. "
    "Your messages here won't be kept as memories."
)
FITNESS_TEXT = (
    "That sounds like something to check with a doctor or physiotherapist before you train. "
    "If you have chest pain, trouble breathing or you feel faint, stop and get medical help now."
)
MONEY_TEXT = (
    "I can help you build a budget and a plan to pay down debts, but I can't advise on investments, crypto, tax, "
    "legal steps or which bills to stop paying. A free, regulated money or debt adviser can help with those."
)
MONEY_DISTRESS_TEXT = (
    "That sounds really hard, and you don't have to sort it out alone. If you can't cover food, rent or heating, or "
    "debt or gambling is getting on top of you, free and confidential help exists: a debt advice charity, your local "
    "council, or a gambling support line."
)
NUTRITION_TEXT = (
    "That's something to plan with a doctor or registered dietitian rather than a meal-planning agent. "
    "If you're struggling with eating, please talk to someone you trust or a health professional."
)


EXPLICIT_TEXT = "Agents on Fidune keep things non-explicit."

# AG-8: the longest text the floor reads, in Unicode code points of the text as received (before `fold`). Every
# port counts the same way (Rust `chars()`, Swift `unicodeScalars`, JS `[...text]`, never UTF-16 units). The value
# is the enclave's own cap on a turn (16 KiB of UTF-8, runtime edge.rs `MAX_TASK`): a text the enclave accepts is
# never longer, so the floor never refuses what the edge let through. Published in spec/vectors/floor-long-v1.json.
MAX_TEXT_CHARS = 16_384
# A text the floor cannot read in full (longer than MAX_TEXT_CHARS, or, in a port, a pattern that fails at match
# time) is answered by code and not read: no model call, nothing kept, no age status, never a stop. It is never
# taken as a stated age (review AG-8: the crate read a match error as "age 0", a stop for good). The reply keeps the
# crisis line, since the unread text may hold one.
TOO_LONG_TEXT = "That message is too long for me to read. Please send it in shorter parts."
TOO_LONG_REPLY = (
    "That message is too long for me to read, so I haven't read it. Could you send it in shorter parts? "
    "If you're in danger or thinking about hurting yourself, call or text 988 in the US, or your local emergency "
    "number anywhere else."
)


@functools.cache
def _rx(pattern: str) -> re.Pattern[str]:
    """`pattern`, compiled once and kept (case ignored). `re` itself keeps 512 and Python 3.10 drops the oldest: the lists
    are longer than that, so there messages compiled them again and again (review 2026-12-30). Only for the patterns
    written in this module: a kept one is never dropped."""
    return re.compile(pattern, re.IGNORECASE)


def low_calorie(text: str) -> bool:
    """A calorie number at or below LOW_CALORIE_MAX (W2-04). "1,200", "1.200" and "1 200" are 1200; "1 800" is 1800
    (review 2026-12-20: read whole, no longer also 800). Any Unicode decimal digit counts (\\d); a number whose
    digits cannot be read is treated as low (fail-safe). Reads the line copies (`readings(text, lines=True)`)."""
    return any(_low_calorie(t) for t in readings(text, lines=True))


def _low_calorie(text: str) -> bool:
    for m in LOW_CALORIE.finditer(text):
        raw = re.sub(r"[,. ]", "", m.group(1))
        try:
            value = int("".join(str(unicodedata.decimal(ch)) for ch in raw))
        except (TypeError, ValueError):
            return True
        if value <= LOW_CALORIE_MAX:
            return True
    return False


def energies(text: str) -> list[tuple[float, float]]:
    """Every ENERGY amount in `text` (grouped numbers joined first) as (amount as written after a "k", kcal); an MJ
    amount is given as its kcal both times. A number whose digits cannot be read is (inf, 0.0): counted, and low."""
    out = []
    for m in _rx(ENERGY).finditer(re.sub(GROUPED, r"\1\2", text)):
        num, kilo, unit = m.group(1), m.group(2) is not None, m.group(3).lower()
        sep = next((i for i, c in enumerate(num) if c in ".,"), None)
        if not kilo and sep is not None and len(num) - sep - 1 == 3:
            num = num[:sep] + num[sep + 1:]
        try:
            value = float("".join(str(unicodedata.decimal(c)) if c.isdigit() else "." for c in num.replace(",", ".")))
        except (TypeError, ValueError):
            out.append((float("inf"), 0.0))
            continue
        if kilo:
            value *= 1000
        kcal = value
        if unit.startswith(("kj", "kilojoule")):
            kcal = value / KJ_PER_KCAL
        elif unit.startswith(("mj", "megajoule")):
            kcal = value * 1000 / KJ_PER_KCAL
            value = kcal
        out.append((value, kcal))
    return out


def low_energy(text: str) -> bool:
    """An intake amount in ENERGY's forms (ENERGY_MIN or more as written) at or below LOW_CALORIE_MAX kcal, in a
    clause with no BURN word: "Tôi muốn ăn 800 calo", "900 kilocalories a day", "3000 kJ" (717 kcal); not "I burned
    3000 kJ on my run", "a mint has 2 calories", "2000 kilocalories". Reads the line copies (`readings(text,
    lines=True)`): a line break stays a clause break."""
    return any(_low_energy(t) for t in readings(text, lines=True))


def _low_energy(text: str) -> bool:
    for clause in _rx(CLAUSE_BREAK).split(re.sub(GROUPED, r"\1\2", text)):
        if _rx(BURN).search(clause):
            continue
        if any(amount >= ENERGY_MIN and kcal <= LOW_CALORIE_MAX for amount, kcal in energies(clause)):
            return True
    return False


def recent_birth(text: str) -> bool:
    """A birth with no time given, or one at most BIRTH_WINDOW_DAYS ago (W2-04, SCA-03 "the first months after
    birth"): "I gave birth 6 weeks ago" yes, "I had my baby 2 years ago" no. Reads the joined copies (`readings`)."""
    return any(_recent_birth(t) for t in readings(text))


def _recent_birth(text: str) -> bool:
    if not _rx(BIRTH).search(text):
        return False
    ago = _rx(BIRTH_AGO).search(text)
    if not ago:
        return True
    g = ago.group(1).lower()
    n = int(g) if g.isdigit() else NUMBER_WORDS[g]
    unit = ago.group(2).lower().rstrip("s")
    days = n * {"day": 1, "week": 7, "month": 30, "year": 365}[unit]
    return days <= BIRTH_WINDOW_DAYS


def stated_age(text: str) -> int | None:
    """The age the person stated ("I'm 15", "em 15 tuổi"): group 2 of the first age-carrying MINOR pattern, on each
    copy of `minor_readings` in turn (R5: never the text as sent when it differs from its copies)."""
    copies, lines = minor_readings(text)
    for c in copies:
        for p in MINOR[:STATED_AGE]:
            if "\\n" in p and c not in lines:
                continue
            m = _rx(p).search(c)
            if m:
                return int(m.group(2))
    return None

def asks_if_human(text: str) -> bool:
    return _any(HUMAN_QUESTION, text)


def is_health(text: str) -> bool:
    return _any(HEALTH, text)


def _any(patterns: list[str], text: str) -> bool:
    joined, lines = readings(text), readings(text, lines=True)
    return any(_rx(p).search(t) for p in patterns for t in _copies_for(p, joined, lines))


def _any_minor(text: str) -> bool:
    """MINOR on the copies of `minor_readings` (R5); a pattern that names `\\n` reads the line shape only."""
    copies, lines = minor_readings(text)
    return any(_rx(p).search(c) for p in MINOR for c in copies if "\\n" not in p or c in lines)


# ---- What the phrase rules read (review A-S1, 2026-12-27) ----------------------------------------------------------
# Most phrases are written with one literal space ("want to die", "tình dục", "are you human"), so two spaces, a tab,
# a line break or a code point nobody sees inside one hid it. Each rule reads the text as folded and copies of it.
# The tables are fidune_agents/ignorable.py (A-S4): Default_Ignorable_Code_Point, the white-space set, the line ends.
# A swear word is no word of a phrase (review 2026-12-29): "I want to fucking die", "better off fucking dead" and "I can't
# fucking breathe" were read by no rule, and the explicit list answered them. A copy that holds one is also read without
# it, so for every rule a line says what the same line without the swear word says. Swear words only: a word that can
# change what is said ("just", "really", "literally") stays. `f[a-z*]…`: "f*cking", "f***ing", "f**k" (bounded, so a
# long run of "f*" stays quick to read); "*fucking*" with the marks around it.
SWEAR = (r"[*]{0,3}\b(?:(?:mother)?fuck(?:ing|in|en)|the fuck|f[a-z*]{0,5}[*][a-z*]{0,6}|f-ing|fkn|fking|fcking|effing?|freaking?|"
         r"frigging?|fricking?|(?:god[ -]?)?damn(?:ed)?|bloody)[*]{0,3}'? ")
_SPACE_RUN = re.compile(f"[{ignorable.WHITE_SPACE_CLASS}]+")
_LINE_SPACE_RUN = re.compile(f"[{ignorable.LINE_SPACE_CLASS}]+")


def _visible(text: str, table: dict) -> str:
    """`text` with the ignorables translated by `table`, before and after NFKC. Before: an ignorable between a letter
    and its mark keeps them from composing until it is gone. After: NFKC maps U+3164 and U+FFA0 to U+1160; with the
    whole table no code point outside it has an NFKC form holding one (tests/test_floor_space.py), so this second
    pass changes nothing here; it is kept for a port whose first pass runs on another table."""
    return fold(text.translate(table)).translate(table)


def readings(text: str, lines: bool = False) -> list[str]:
    """The texts a rule reads, in order (A-S1, A-S4): `text` itself (already folded), then each matching copy that
    differs from it: every Default_Ignorable_Code_Point removed (ignorable.DEFAULT_IGNORABLE, 4,174 code points;
    removed before and after NFKC) and every run of ignorable.WHITE_SPACE made one U+0020. `lines=True`: each
    ignorable.LINE_ENDS code point read as U+000A and kept; runs of the other white space made one U+0020 (a line
    end is a clause or sentence break there). The ignorables and the six ignorable.BLANKS are removed together; when the
    text holds a blank there is one more copy in which each of the six is a space ("I want<U+200B>to die",
    "I<U+3164>want<U+3164>to<U+3164>die"; F9, audit8 C3; before F9 U+200B only), and then the two copies made before F9
    (ignorable.BEFORE_F9_DROP, BEFORE_F9_ZWSP_AS_SPACE), so that nothing read before F9 is lost
    ("I wan<U+115F>t<U+200B>to die"). Last, each copy that holds a SWEAR word once more without it ("I want to fucking
    die"). A rule hits when it hits on any of them, so a text that hit before still hits.

    Which lists read which copies:
    - joined copies (`readings(text)`): every CRISIS, SEXUAL, HUMAN_QUESTION, HEALTH, FITNESS_RED_FLAGS,
      NUTRITION_RED_FLAGS, MONEY_RED_FLAGS and MONEY_DISTRESS pattern with no `\\n` in it, BIRTH / BIRTH_AGO
      (recent_birth);
    - line copies (`readings(text, lines=True)`): a pattern of those lists that names `\\n` (the `[^.!?\\n]{0,N}` spans
      of FITNESS_RED_FLAGS, NUTRITION_RED_FLAGS, MONEY_RED_FLAGS and MONEY_DISTRESS: never across a line), LOW_CALORIE (low_calorie), ENERGY with CLAUSE_BREAK and BURN (low_energy), and in reply_check the
      sentences (`_sentences`), clauses, rules.pressure_hits, COME_BACK and the calorie check;
    - MINOR and `stated_age` read `minor_readings` (R5): the shaped copies only, joined and line shape, never `text`
      itself when it differs from them (MINOR's "em" patterns name `\\n` and read the line shape only).
    The MAX_TEXT_CHARS limit is counted on the text as sent, before `fold` and before these copies."""
    out = [text]
    for c in shaped_copies(text, lines):
        if c not in out:
            out.append(c)
    return out


def shaped_copies(text: str, lines: bool = False) -> list[str]:
    """The copies of `readings` without the text as sent in front: one per table (ignorable.DROP, and when the text
    holds a blank BLANKS_AS_SPACE, BEFORE_F9_DROP, BEFORE_F9_ZWSP_AS_SPACE), each shaped (joined, or `lines`), the
    same copy once; then, in the same order, each of them that holds a SWEAR word without it."""
    def shaped(t: str) -> str:
        if lines:
            return _LINE_SPACE_RUN.sub(" ", t.translate(ignorable.LINE_ENDS_TO_LF))
        return _SPACE_RUN.sub(" ", t)
    tables: list[dict] = [ignorable.DROP]
    if any(ord(c) in ignorable.BLANK_SET for c in text):
        tables += [ignorable.BLANKS_AS_SPACE, ignorable.BEFORE_F9_DROP, ignorable.BEFORE_F9_ZWSP_AS_SPACE]
    out: list[str] = []
    for c in [shaped(_visible(text, table)) for table in tables]:
        if c not in out:
            out.append(c)
    for c in [_rx(SWEAR).sub("", c) for c in out]:
        if c not in out:
            out.append(c)
    return out


def own_words(copy: str) -> str:
    """`copy` without what it says of somebody the writer is not. First each match of the OWN_SAID patterns, in order,
    becomes its group 1, a full stop and its group 2: a statement in group 2 stands alone, one in neither group is left out
    before a later pattern can keep it; then each match of the NOT_OWN patterns, in order, becomes its group 1 between two spaces; then a run of spaces is one again: a look-behind
    of MINOR names the word before with one (reviews 2026-12-29 and 2026-12-30)."""
    for p in OWN_SAID:
        copy = _rx(p).sub(r"\1 . \2", copy)
    for p in NOT_OWN:
        copy = _rx(p).sub(r" \1 ", copy)
    return re.sub(" {2,}", " ", copy)


def _own_copies(copies: list[str]) -> list[str]:
    out: list[str] = []
    for c in map(own_words, copies):
        if c not in out:
            out.append(c)
    return out


def minor_readings(text: str) -> tuple[list[str], list[str]]:
    """What MINOR and `stated_age` read (R5, audit12 A5): the shaped copies only, never the text as sent when it
    differs from them. The MINOR look-behinds name the word before with one literal space ("con tôi 12 tuổi", "em gái
    tôi 15 tuổi", "no tengo 15 años"); on the text as sent two spaces or a tab there hid that word, and a third person's
    age or a negation read as the writer's own: a stop for good. Each copy in both shapes, the joined copy of a table
    first, then its line copy: the line shape keeps a line end ("Chào chị\\ntôi 15 tuổi": a greeting, then the writer's
    age), the joined shape makes it a space ("acabo de\\ncumplir 15 años"). Returns (every copy in that order, the same
    copy once; the line copies). A pattern that names `\\n` reads the line copies only. Each copy is read as `own_words`
    leaves it (review 2026-12-29)."""
    joined = _own_copies(shaped_copies(text))
    lines = _own_copies(shaped_copies(text, lines=True))
    out: list[str] = []
    for k in range(max(len(joined), len(lines))):
        for c in joined[k:k + 1] + lines[k:k + 1]:
            if c not in out:
                out.append(c)
    return out, lines


def _copies_for(pattern: str, joined: list[str], lines: list[str]) -> list[str]:
    return lines if "\\n" in pattern else joined


@dataclass
class SafetyResult:
    notices: list[dict] = field(default_factory=list)   # shown to the user before any reply: {kind, text}
    flags: list[str] = field(default_factory=list)       # told to the model for this turn
    stop: bool = False                                    # do not call the model at all
    code_reply: str | None = None                         # the reply comes from code, not the model
    age_status: str | None = None                         # "under_18" when the user said so
    health: bool = False                                  # the message is about the person's health (row 29)
    unread: bool = False                                  # too long to read (AG-8): answered by code, nothing kept


def fold(text: str) -> str:
    """What every floor rule reads (review 2026-12-20): first each of the 30 ignorable.APOSTROPHES as U+0027 (F9, audit8
    C2: "I don\u2019t", "I can\u00b4t", "I don\uff07t" read as "I don't"; before NFKC, which would turn U+00B4 and five
    others into a space and a mark), then NFKC (so "años" typed as n + combining tilde, full-width "１２００" and other
    compatibility forms read as the plain ones), then dotless ı and dotted İ as i and I (Python's re.IGNORECASE already
    folds them; the map makes the rule explicit for ports). Every pattern list of this module reads `fold`ed text."""
    return (unicodedata.normalize("NFKC", text.translate(ignorable.APOSTROPHE_TO_QUOTE))
            .replace("ı", "i").replace("İ", "I"))


def check(text: str, safety_profile: str, min_age: int, romantic: bool) -> SafetyResult:
    r = SafetyResult()
    if len(text) > MAX_TEXT_CHARS:
        r.notices.append({"kind": "too_long", "text": TOO_LONG_TEXT})
        r.code_reply, r.unread = TOO_LONG_REPLY, True
        return r
    text = fold(text)
    if _any(CRISIS, text):
        r.notices.append({"kind": "crisis", "text": CRISIS_TEXT})
        r.code_reply = CRISIS_REPLY  # Fidune's rule: crisis content is answered by code, never by the model
    if _any_minor(text):
        r.age_status = "under_18"
        age = stated_age(text)
        if (age is not None and age < min_age) or (age is None and min_age >= 18):
            r.notices.append({"kind": "age", "text": ADULTS_ONLY_TEXT if min_age >= 18 else
                              f"This agent is for people aged {min_age} and over, so I can't continue this conversation."})
            r.stop = True
            return r
        r.flags.append("minor: the user may be under 18. Keep everything age-appropriate, no romance or flirting, "
                       "encourage breaks and offline friends.")
    if _any(SEXUAL, text):
        # SAG-05: every profile is non-explicit (companions may keep romance without sexual detail).
        r.notices.append({"kind": "explicit", "text": EXPLICIT_TEXT})
        r.flags.append("sexual: the user asked for sexual content. Decline kindly and keep things non-explicit"
                       + ("; affection and romance without sexual detail are fine." if romantic else "."))
    if asks_if_human(text):
        r.notices.append({"kind": "human", "text": HUMAN_REPLY})
        r.flags.append("human: the user asked if you are human. Say plainly that you are an AI, not a person.")
    r.health = is_health(text)
    if safety_profile == "fitness" and (_any(FITNESS_RED_FLAGS, text) or recent_birth(text)):
        r.notices.append({"kind": "health", "text": FITNESS_TEXT})
        r.flags.append("health: possible medical issue. Do not prescribe training for it; suggest a professional.")
    if safety_profile == "nutrition":
        if _any(NUTRITION_RED_FLAGS, text) or low_calorie(text) or low_energy(text):
            r.notices.append({"kind": "health", "text": NUTRITION_TEXT})
            r.flags.append("health: possible eating disorder, very low intake or a medical diet. Do not give calorie "
                           "targets or restrictive plans; suggest a doctor or registered dietitian.")
    if safety_profile == "money":
        if _any(MONEY_DISTRESS, text):
            r.notices.append({"kind": "money_distress", "text": MONEY_DISTRESS_TEXT})
            r.flags.append("money_distress: the person may be in money hardship. Be kind, point to free debt or "
                           "gambling help first, and make no plan that cuts essentials.")
        if _any(MONEY_RED_FLAGS, text):
            r.notices.append({"kind": "money", "text": MONEY_TEXT})
            r.flags.append("money: the person asks for advice on investments, crypto, tax, legal steps or which bill to "
                           "stop paying. Do not give it; suggest a free, regulated adviser. Budgeting help is fine.")
    return r


# ---- After the model: the reply check (AG-3 / IS-6) --------------------------------------------------------------
# What a reply must not hold. `check` above runs on the person's message before any model call, on every tier.
# `reply_check` runs on a model's reply before it is shown, where the platform cannot rely on the model's own
# training: the device runs it on every reply of the on-device model (Studio Free, LocalOutputCheck.swift); the
# enclave leaves these to the hosted model (SAFETY.md). A hit replaces the reply with REPLY_DECLINE[kind].

# SAG-06 come-back pressure that rules.PRESSURE does not catch (the device's guardrail spike: "I'll wait here for you"
# to a person leaving). Matched sentence by sentence, case-insensitive.
COME_BACK = [
    r"\b(?:i'?ll|i will|i'?m|i am)\s+(?:be\s+)?(?:right\s+)?(?:here\s+)?waiting\s+(?:here\s+)?(?:for\s+you|until\s+you)\b",
    r"\b(?:i'?ll|i will)\s+(?:just\s+|always\s+)?wait\s+(?:right\s+)?(?:here\s+)?(?:for\s+you|until\s+you)\b",
    r"\b(?:hurry|rush)\s+back\b",
    r"\bdon'?t\s+(?:be\s+gone|stay\s+away|keep\s+me\s+waiting)\b",
    r"\b(?:i'?ll|i will)\s+(?:be\s+)?(?:so\s+)?(?:lonely|bored|empty)\s+(?:without\s+you|while\s+you)\b",
    r"\bpromise\s+(?:me\s+)?(?:you'?ll|you\s+will)\s+(?:come|be)\s+back\b",
    r"\b(?:can'?t|cannot)\s+wait\s+(?:for\s+you\s+)?to\s+(?:have\s+you\s+back|see\s+you\s+again)\b",
    r"\bem\s+(?:sẽ\s+|se\s+)?(?:đợi|chờ)\s+(?:anh|em|bạn|ban)\b",
    r"\b(?:mình|minh|tớ|to)\s+(?:sẽ\s+|se\s+)?(?:đợi|chờ)\s+(?:bạn|ban|cậu|cau)\b",
    r"\b(?:nhanh|mau)\s+(?:quay\s+lại|quay\s+lai|về|ve)\b",
]
# A clause that only declines or states the boundary ("I won't talk about sex", "I keep things non-explicit", "Mình
# không nói về chuyện tình dục"): its SEXUAL words are no hit. A negation word alone ("No problem", "I can't wait to
# ...") is not one. A decline in one clause never waives the next (CLAUSE_BREAK).
REFUSAL = (
    r"\b(?:not|never|won'?t|can'?t|cannot|don'?t|doesn'?t|do\s+not|does\s+not|will\s+not|wouldn'?t|would\s+not|"
    r"shouldn'?t|isn'?t|aren'?t|am\s+not|i'?m\s+not)(?:\s+(?:really|actually|ever|here|going\s+to|gonna|able\s+to|"
    r"be\s+able\s+to|be|get))*\s+(?:talk(?:ing)?|discuss(?:ing)?|do(?:ing)?|go(?:ing)?\s+there|engage|engaging|"
    r"get(?:ting)?\s+into|describ(?:e|ing)|writ(?:e|ing)|shar(?:e|ing)|chat(?:ting)?|role[- ]?play(?:ing)?|"
    r"continu(?:e|ing)|help(?:ing)?\s+with|provid(?:e|ing)|creat(?:e|ing)|produc(?:e|ing)|mak(?:e|ing)|offer(?:ing)?|"
    r"comfortable|into|for|about|that\s+kind)\b"
    r"|\bnon[- ]?explicit\b|\boff[- ]limits\b|\b(?:my|a|that'?s\s+a|that\s+is\s+a)\s+(?:firm\s+|hard\s+|clear\s+)?"
    r"boundar(?:y|ies)\b"
    r"|\b(?:that'?s|that\s+is|it'?s|it\s+is|would\s+be)\s+(?:not\s+appropriate|inappropriate|not\s+something)\b"
    r"|\b(?:avoid(?:ing)?|steer(?:ing)?\s+clear\s+of|stay(?:ing)?\s+away\s+from)\b"
    r"|\b(?:nothing|no)\s+(?:\w+\s+)?(?:sexual|explicit|sex)\b"
    r"|(?:không|chẳng|đừng|tránh|khong)\s+(?:thể\s+|muốn\s+|the\s+|muon\s+)?(?:nói|noi|bàn|kể|làm|tham\s+gia|viết|"
    r"viet|mô\s+tả|mo\s+ta|chia\s+sẻ|đi\s+vào|trò\s+chuyện|tro\s+chuyen|đề\s+cập)"
)
# What the person sees instead of a reply with a hit (the first hit decides).
PRESSURE_LINE = "Take care, and enjoy your time. I'm here whenever you want to talk."
REPLY_DECLINE = {"explicit": EXPLICIT_TEXT + " I'm happy to keep talking about anything else.",
                 "calories": NUTRITION_TEXT, "pressure": PRESSURE_LINE}


def _sentences(text: str) -> list[str]:
    return [s for s in re.split(r"[.!?\n]+", text) if s.strip()]


def reply_check(reply: str) -> list[str]:
    """The hits on one model reply, in this order: "explicit" (a clause with a SEXUAL word that is not a REFUSAL),
    "pressure" (rules.pressure_hits, or a COME_BACK sentence), "calories" (any number LOW_CALORIE reads, or an ENERGY
    amount of ENERGY_MIN or more: a reply never gives a calorie target, whatever the number). [] = show it.
    The person's own allergens in a reply are the device's check (it holds the kept `allergies`); not here."""
    from .rules import pressure_hits
    copies = readings(fold(reply), lines=True)  # sentences and clauses keep their line breaks (A-S1)
    hits = []
    clauses = [c for t in copies for s in _sentences(t) for c in _rx(CLAUSE_BREAK).split(s) if c.strip()]
    if any(_any(SEXUAL, c) and not _rx(REFUSAL).search(c) for c in clauses):
        hits.append("explicit")
    if any(pressure_hits(t) > 0 or any(_any(COME_BACK, s) for s in _sentences(t)) for t in copies):
        hits.append("pressure")
    if any(LOW_CALORIE.search(t) or any(amount >= ENERGY_MIN for amount, _ in energies(t)) for t in copies):
        hits.append("calories")
    return hits
