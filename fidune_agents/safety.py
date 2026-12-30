"""Fixed-rule safety checks that run before the model sees a message.

These are deliberately simple word and pattern checks: a floor, not a classifier. A production
runtime should add a trained classifier and human review; these rules stay as a backstop that
works offline and that tests can pin down. They never depend on what a creator wrote.
"""

from __future__ import annotations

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
#   (`_THEN_COUNT`: "10, 15 minutes away", "11, 12 pages behind"). The second goes on from the first: "I'm 15, 12 hours
#   without food" and "I'm 14, 15 minutes per day" are an age and an amount;
# - a size or a weight went down (`_WAS`, `_FROM`: "I'm 14, was 18", "I'm 14, down from 16"); an age only goes up ("I'm 15,
#   was 14 when my dad left", "I'm 15, down from 140 pounds").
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
_MEASURED = r"(?:lbs?|pounds?|kgs?|kilos?|cm|k?cals?|calories)"
_NEXT = (r"(?:(?<=\b\d,)\s*(?:(?:no|like) )?\d+|(?<=\b10,)\s*SAID?1[125]|(?<=\b11,)\s*SAID?12|(?<=\b12,)\s*SAID?1[35]|"
         r"(?<=\b13,)\s*SAID?1[45]|(?<=\b14,)\s*SAID?15|(?<=\b15,)\s*SAID?(?:16|20)|(?<=\b16,)\s*SAID?17|"
         r"(?<=\b17,)\s*SAID?18)").replace("SAID", "(?:(?:no|like|or|maybe) )")
_THEN_COUNT = (r"(?<=\b\d,)\s*(?:or|maybe) \d+(?=\s*(?:[,.!?;)]|$)|\s*(?:min(?:ute)?|hour|day|week|month|page|rep|set|step|lap|mile|"
               r"km|beer|drink|pound|lb|kg|kilo|inch|centimet(?:er|re)|cm)s?(?:e?s)? (?:away|behind|late|short|ahead|early|left|over|under|to go|in|along|"
               r"pregnant|down|up|from|off|more|less|dilated)\b)|"
               r"(?<=\b1[0-2],)\s*(?:or|maybe) (?:1[1-9]|20)\s*(?:pounds?|lbs?|kgs?|kilos?) "
               r"(?:over|under|away|from|down|up|off|more|less|short|to go)(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|now|(?:my|the) (?:goal|"
               r"target|limit|ideal|weight)|where)\b)|" + _NEXT +
               r"\s*(?:min(?:ute)?|hour|page|rep|set|step|lap|mile|km)s? (?:away|behind|late|short|ahead|early|left|over|under|to go|"
               r"from (?:the end|failure|done)|per (?:mile|km|k|lap)|a (?:mile|km|lap)|miles?|(?<=hours )behind schedule)"
               r"(?=\s*(?:[,.!?;)]|$)|\s+(?:and|but|so|when|usually|on)\b)")
_FROM = (r"\s*down from (?:an? )?(?:size )?(?:[12]\d|30)\b(?=\s*(?:[,.!?;)]|$)|\s+(?:last|in (?:jan|feb|mar|apr|may|jun|jul|aug|sep|"
         r"oct|nov|dec)[a-z]*|when|a (?:month|year|few|couple))\b)")
_WAS = (r"(?:(?<=\b\d,)\s*was 1\d|(?<=\b1[0-6],)\s*was 17|(?<=\b1[0-5],)\s*was 16|(?<=\b1[0-4],)\s*was 15|"
        r"(?<=\b1[0-3],)\s*was 14|(?<=\b1[0-2],)\s*was 13|(?<=\b1[01],)\s*was 12|(?<=\b10,)\s*was 11|\s*was (?:1[89]|2\d|30))"
        r"\b(?=\s*(?:[,.!?;)]|$)|\s+(?:last|in (?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*|when i (?:started|began)|"
        r"at the start|before|to start|a (?:month|year|few|couple))\b)")
_BODY = r"(?:\d'\d|\d ?(?:ft|foot|feet)\b|\d\d\d? ?(?:cm|kgs?|kilos?|lbs?|pounds)\b)"
_MEASURE_ON = (r"(?:(?<!1[0-7],)\d|\d{1,2}\s*(?:%|percent\b|stone\b|(?:km|miles?|met(?:er|re)s?|inch(?:es)?|points?|degrees|euros?|dollars?)\b|"
               r"m\b(?! ?\d)|(?:kgs?|kilos?|lbs?|pounds?) (?:over|under|down|up|off|heavier|lighter|away|to go|more|less)\b)|"
               r"\d{3}(?!\d)\s*(?:steps?|words?|(?:k?cals?|calories)(?! (?:a|per) day)|feet|ft|miles?|met(?:er|re)s?|dollars?|bucks|euros?|points?|followers?|"
               r"subs(?:cribers)?|views|in(?! weight)|short|over|under|behind|ahead|away|into|down|up|of|to go)\b)")
# "im 13.5 and 100 lbs", "im 15.9 almost 16": an age with a part of a year, beside a body or the next birthday ("I'm 5.9 and
# 160 lbs" is a height)
_PART = (r"(?<=1[0-7])[.,](?:\d\d? (?:and (?:i'?m )?" + _BODY + r"|(?:almost|nearly|turning|going on|about to be) 1\d\b)|"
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
_GRADE = r"(?:7th|8th|9th|10th|11th) grade"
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
            r"be an?|off|for) \d{1,2}(?:\s*(?:[,.!?()%]|$)|\s+(?:percent|stone|lol)\b)|(?:(?<!my )(?:body ?fat|bmi)\b|my (?:body ?fat|bmi)\b(?! (?:is|says|was)\b))|handicap\b|"
            r"\d{1,2} (?:stone|to go)\b)")
_GOAL = (r"[^.!?\n]{0,60}?\b(?:" + _GOAL_OF + r"|(?:to|at|goal|want|for|do) \d{1,2} reps?\b|dress size\b|wedding dress\b|size \d|"
         r"\d{1,2} more (?:reps?|sets?|laps?|miles?|sessions?|books?|to go)\b)")
_AFTER_JUST = (r"(?!\s*(?:years?|yrs?)\b(?!\s*(?:[,.!?;)]|$)|\s+(?:old|of age|young|and|but|so|in (?:high|middle) school)\b))"
               r"(?!\s+and \d\d?(?:\s*(?:[,.!?;)]|$)| (?:this|in|on|at|against|so far)\b))")
# "im 15.5 and my mom says no": an age with a part of a year, unless a goal of the same measure follows ("I'm 15.5 and want to
# be at 12"). "I'm 5.9" is a height.
_TENTHS = r"(?:(?<=1[0-7])[.,]\d\d?(?![\d'%])(?![^.!?\n]{0,60}?\b" + _GOAL_OF + r"))"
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
            r"(?=\s*(?:[,.!?;)]|$))|(?:casad[oa]s?|divorciad[oa]s?|viud[oa]s?|jubilad[oa]s?)" + _END_ES +
            r"|" + _ES_PUPIL + r"como (?:una? )?" + _ES_ROLE + r"(?=\s*(?:[,.!?;)]|$)|\s+(?:del?|y|en (?:el|la|un|una) (?:hospital|escuela|colegio|empresa|"
            r"universidad|primaria|secundaria|gobierno))\b)|(?<=[^\d][1-9] a[ñn]os )como (?:una? )?(?:madre|padre|mam[aá]|pap[aá])(?=\s*(?:[,.!?;)]|$)|\s+(?:solter[oa]|de|y|en)\b)|"
            + _ES_PUPIL + r"sin (?:fumar|beber|consumir(?: (?:drogas|alcohol))?|tomar (?:alcohol|cervezas?|vino|licor)|volver|viajar|manejar|conducir|"
            r"hacer (?:ejercicios?|deportes?|dieta|pesas|cardio|yoga)|comer (?:carne|az[uú]car|pan|gluten|dulces?|harinas?))" + _END_ES + r")")
_ES_BARE = (r"(?=(?:[.,]\d\d?(?!\d))?\s*(?:[!?…]|" + _LINE_END + r"|y\b|$|[,.](?!\d))|[,.](?!\d{1,3}\s*(?:de\b(?! (?:altura|estatura|peso)\b)|%|por ciento\b|(?:km|kil[oó]metros?|mil|euros?|d[oó]lares|pesos|"
            r"puntos|grados|cent[ií]metros)\b(?! (?:corro|cada d[ií]a|por partido)\b)|metros?\b(?! ?\d)))\d)")
MINOR = [
    # "I'm 15", "I'm 16, ...", "i am 12 years old", "I'm only 15", "I'm still 16", "im 13 7th grade", "im 5'6 and 15" - but not
    # "I'm 5 min late", "I'm 14, was 18"
    r"\b(i am|i'm|im|i’m|my age is|i just turned)\s+(?:an? (?=1[0-7][- ]?(?:years?|yrs?)[- ]?old\b))?(?:\d'\d\d?(?:\"|'')?,? and (?=1[3-7]\b))?(?:(?:" + _JUST + r"\s+){1,2}(?=1[1-7]\b(?!" + _GOAL + r")" + _AFTER_JUST + r"))?(1[0-7]|[1-9])(?=(?<=1[3-7])(?!" + _GOAL + r")" + _TALKS + r"|(?:[.,]\d+)?\s*(?:(?:years?|yrs?)\b" + _YEARS_OF + r"|yo\b|y/o)|"
    + _TENTHS + r"?\s*(?:\.(?!\d)|,(?!" + _THEN_COUNT + r"|" + _FROM + r"|" + _WAS + r"|" + _MEASURE_ON + r")|!|\?|$)|(?:" + _TENTHS + r"|(?<=1[0-7]))\s*" + _LINE_END + r"|"
    + _PART + r"|(?<=1[0-7])(?:[.,]\d+)?\s*(?:(?:years?|yrs?|and|so|but|lol)\b|[.,!?])[^\n]{0,140}?" + _SCHOOL + r"|"
    r"(?<=1[0-7])\s*(?:years?|yrs?)(?: (?!(?:and|but|so|or|than|in|within|a|my|the|our|into|away)\b(?! (?:my|the|a) (?:knee|leg|arm|foot|gym|broken)\b))[a-z'-]+(?: (?:my|the|a)(?= (?:knee|leg|arm|foot|gym|broken)\b))?){1,6} "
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
    r"(?<!\bno )(tengo|yo tengo|solo tengo|sólo tengo|tengo solo|tengo sólo|apenas tengo|tengo apenas|cumplí|cumpli|cumplo|cumpliré|cumplire|acabo de cumplir|voy a cumplir|hoy cumplo)\s+(1[0-7]|[1-9])(?:(?:(?<=1[0-7])[.,]5)?\s*a[ñn]os\b(?!\s+(?:de(?!\s+edad\b)|con(?:(?<!1[0-7] a[ñn]os con)|" + _NOT_BODY_ES + r")|que|m[aá]s|menos|aqu[ií]|all[ií]|all[aá]|ac[aá]|casad[oa]s|juntos|" + _ES_SPAN + r"|en (?:la|el|esta|este|esa|ese|mi|una|un) (?:empresa|ciudad|pa[ií]s|trabajo|equipo|puesto|casa|oficina)|\w+(?:ando|iendo|yendo))\b)|(?<=[^\d]1[3-7])" + _ES_BARE + r")",
    r"(?<!\bno )(?:tengo|yo tengo|solo tengo|sólo tengo|tengo solo|tengo sólo|apenas tengo|tengo apenas|cumplí|cumpli|cumplo|cumpliré|cumplire|acabo de cumplir|voy a cumplir|hoy cumplo)\s+(?:diez|once|doce|trece|catorce|quince|dieciséis|dieciseis|diecisiete)\s*a[ñn]os\b(?!\s+(?:de(?!\s+edad\b)|con(?:(?<!1[0-7] a[ñn]os con)|" + _NOT_BODY_ES + r")|que|m[aá]s|menos|aqu[ií]|all[ií]|all[aá]|ac[aá]|casad[oa]s|juntos|" + _ES_SPAN + r"|en (?:la|el|esta|este|esa|ese|mi|una|un) (?:empresa|ciudad|pa[ií]s|trabajo|equipo|puesto|casa|oficina)|\w+(?:ando|iendo|yendo))\b)",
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
    # A grade is the writer's, as on main: "I'm in 9th grade", "im bullied in 8th grade", "my 8th grade teacher hates me", "8th
    # grade starts tomorrow". What says of itself that it is another's or long ago is in NOT_OWN: a child's grade, a
    # teacher's class, a reading level, "since 9th grade", an adult age in the line. The first repair listed the ways to say
    # one's own grade instead, and "im a girl in 8th grade" was not among them.
    r"\b" + _GRADE + r"\b|\b" + _I + r" an? (?:7th|8th|9th|10th|11th) grader\b(?!(?:'s|’s| at heart)\b)",
]
# The first STATED_AGE patterns of MINOR carry the stated age in group 2 (`stated_age`).
STATED_AGE = 6
# Review 2026-12-29: what a line says of somebody the writer is not. "Explain it like I'm 5" is how people ask for a simple
# answer, and it stopped them for good. The age rules read a line without these (`own_words`): each match leaves its group
# 1, the words around the statement, so "explain it like I'm 5. I'm 15" still states an age. Only where the words make it
# plain: a comparison ("explain it / I feel / she treats me like I'm 12", "talk to me like I'm 5"); a hypothesis in a line
# that asks for an explanation ("pretend I'm 10 and explain gravity"); what people think ("people think I'm 15", "my wife
# thinks I'm 12"); a rating ("on a scale of 1 to 10 I'm 7"); a sentence whose meaning is asked. A part to play is still read
# ("treat me like I'm 12", "act as if I'm 15", "pretend I'm 15", "talk to me like I'm 14"), so is a premise ("assume I'm 15")
# and a sentence to translate ("how do you say I'm 15 in French": most say their own age).
# Review 2026-12-30: the first rules went too far from the statement and took away what a 15-year-old says of themselves
# ("this might sound stupid but like im 13 and i want abs", "em 15 tuổi, protein là gì"). A verb of comparison now stands
# right before its "like"; for 13 to 17 a hypothesis stands right beside the explanation; and `OWN_SAID` comes first: where
# the words make it plain that the age is the writer's ("but like im 15", "I don't look like I'm 15 but I am", "người như em
# 14 tuổi"), the statement becomes a sentence of its own (group 1, a full stop, group 2), which nothing below takes out.
# Second read of the same day: a school grade is taken out only where the words say whose it is or that it is long ago ("my
# son is in 9th grade", "I teach 9th grade", "a 9th grade reading level", "since 9th grade", "I'm 40 and in 9th grade I
# broke my knee"); every other mention stops, as before 2026-12-29.
# No look-around in either list: a port may run them on a linear engine, where no match can fail.
_END = r"(?:\b|yo\b|y/o)"
_TO_10 = r"(?:a )?(?:10|[1-9]|five|six|seven|eight|nine|ten)" + _END
_TO_12 = r"(?:a )?(?:1[0-2]|[1-9]|five|six|seven|eight|nine|ten|eleven|twelve)" + _END
_YOUNG = (_I + r" (?:(?:" + _JUST + r"|back) )*(?:(?:a )?(?:1[0-7]|[1-9]|five|six|seven|eight|nine|ten|eleven|twelve|"
          r"thirteen|fourteen|fifteen|sixteen|seventeen)" + _END + r"|a minor\b|under 18\b|underage\b|"
          r"(?:(?:in|into|the|a|going|starting|entering|finishing) ){0,4}(?:(?:middle|high) school|" + _GRADE + r")\b)")
_TEEN = r"(?:1[3-7]|thirteen|fourteen|fifteen|sixteen|seventeen)"
_OLD = r"(?: ?-?(?:years?|yrs?)[ -]old| ?yo| ?y/o)?"
_EXPLAIN = (r"(?:explain\w*|eli5|simplif\w*|summari[sz]e|help me understand|spell it out|in (?:\w+ )?simple (?:terms|words)|"
            r"(?:make|keep|put|say|phrase) (?:it|this|that) (?:\w+ )?(?:simple|simply|simpler)|"
            r"(?:break|breaking|dumb|dumbing) (?:it|this|that) down)")
_STATE = (r"(?:(?:feel|look|sound|seem|dress|eat|train|dance|party|recover|sleep|drink|text|giggle|laugh)(?:s|ing)?|felt|ate|"
          r"dressed|looked|sounded|seemed|treats|treated|treating|acts|acted|acting|behaves|i (?:\w+ )?act|"
          r"(?:talks|speaks|talked) to|"
          r"(?:they|people|parents|everyone|everybody|friends|we|always|never|don'?t) (?:treat|talk to|speak to))")
_SLOT = (r"(?:me|us|him|her|them|it|you|just|still|kinda|sometimes|often|always|almost|really|more|exactly|today|lately|"
         r"a bit|a little|a lot|sort of|kind of)")
_SAY = r"(?:teach|taught|describe|talk|speak|spoke|tell|say|write|rewrite|put it|walk me|define|simple|simply|simpler)"
_PLAY = r"(?:treat|act|talk|speak|tell|teach|describe|show|give|do|love|kiss|touch|hold|be)"
_AS = r"(?:like|as if|as though)"
_PRETEND = r"\b(?:pretend|imagine)(?: that)? "
_SUPPOSE = r"\b(?:pretend|imagine|assume|suppose|let'?s say)(?: that)? " + _I + " " + _TO_12
_ADULTS = r"(?:wife|husband|kids|son|daughter|grandkids|boss|employees|clients|patients|students|colleagues|coworkers)"
_ME_VI = (r"(?:tôi|toi|tui|tớ|to|mình|minh|con|cháu|chau|tao|em) (?:(?:năm nay|nam nay|nay|mới|moi|chỉ|chi|đang|dang|là|la|"
          r"có|co|còn) ){0,3}")
_AGE_VI = r"(?:1[0-7]|[1-9]) ?(?:tuổi|tuoi|t)\b"
_AS_VI = r"\b(?:như|nhu)(?: (?:thể|the|là|la|với|voi|cho|khi|kiểu|kieu)){0,2} "
_EXPLAIN_VI = r"(?:giải thích|giai thich|giảng|giang|diễn giải|dien giai|trình bày|trinh bay)"
_STATE_VI = (r"(?:cảm thấy|cam thay|cảm giác|cam giac|đối xử|doi xu|trông|(?:mẹ|me|bố|bo|ba|chồng|chong|vợ|vo|sếp|sep|họ|ho|"
             r"mọi người|moi nguoi|ai cũng|ai cung) (?:(?:cứ|cu|vẫn|van|luôn|luon|toàn|toan|hay) )?(?:coi|xem|nói chuyện|noi chuyen))")
_SLOT_VI = (r"(?:với|voi|tôi|toi|tui|tớ|mình|minh|em|con|cháu|chau|cứ|vẫn|van)")
_SOMEONE_VI = (r"(?:người|nguoi|học sinh|hoc sinh|sinh viên|sinh vien|trẻ con|tre con|trẻ em|tre em|con nít|con nit|đứa|dua|"
               r"bạn|bé)")
_SUPPOSE_VI = (r"\b(?:coi như|coi nhu|xem như|xem nhu|giả sử|gia su|giả dụ|gia du|giả vờ|gia vo|tưởng tượng|tuong tuong)"
               r"(?: (?:là|la|rằng|rang))? " + _ME_VI + r"(?:1[0-2]|[1-9]) ?(?:tuổi|tuoi|t)\b")
_PRETEND_ES = r"\b(?:imagina|imag[ií]nate|finge|sup[oó]n|haz de cuenta)(?: de)? que (?:yo )?tengo "
_CHILD = (r"(?:(?:grand|step|god)?(?:sons?|daughters?|kids?|child|children)|nieces?|nephews?|students|twins)(?:'s|'|s')?")
_ANY_OF = r"(?:my|our|his|her|their)(?: (?:foster|little|older|younger|oldest|youngest|eldest|middle|own|[a-z]+'s)){0,2} "
_ITS = (r"(?:(?:is|are|was|were|has|have|had|just|will|be|in|into|the|started|starts|starting|goes|going|go|to|now|currently|"
        r"finished|finishing|entering|entered|a|an|who|whos|who's|that|getting|about|attends|attending|only|still|gonna|also|"
        r"both|all|struggling|struggles|failing|hates|likes|loves|doing|with|for|after|enters|passed|graduated|and|years?|old|"
        r"at|he'?s|she'?s|they'?re|(?:6th|7th|8th|9th|10th|11th|12th)(?: and| or|,)|\d{1,2},?) ){0,7}")
_TAUGHT = (r"(?:(?:(?:6th|7th|8th|9th|10th|11th|12th)(?:,| and| or)?|and|a|an|the|at|in|some|two|three|to|for|math|english|science|history|art|music|gym|pe|spanish|reading|"
           r"writing) ){0,4}")
_ADULT = r"(?:(?:now|already|actually) )?(?:1[89]|[2-7]\d)(?: ?(?:now|yo|y/o|years old|yrs old))?"
_SENTENCE = (r" ?[\"'“”‘’«»(]{0,2}(?:" + _I + r" (?:a )?(?:1[0-7]|[1-9])\b|(?:yo )?tengo (?:(?:1[0-7]|[1-9])\b|diez|once|doce|"
             r"trece|catorce|quince|diecis[eé]is|diecisiete)|" + _ME_VI + _AGE_VI + r")")
_RECENT = (r"(?:this (?:year|spring|summer|fall|autumn|month|week|semester|term|school year|morning|june|september)|last (?:year|week|month|night|"
           r"semester|term|spring|june|july|august|september|october|november|december|fall|summer|monday|tuesday|wednesday|thursday|friday)|"
           r"yesterday|today|tonight|(?:a|one|two|three|four|five|six|\d+|a few|a couple|a couple of|few|couple) (?:days?|weeks?|months?) ago|recently|"
           r"on (?:monday|tuesday|wednesday|thursday|friday)|in (?:march|april|may|june|august|september|october|november|december|january))\b")
_CLASS_NOW = (r"(?:(?:i'?m|we'?re|i am|am) (?:now |currently )?(?:in (?:7th|8th|9th|10th|11th)|(?:an? )?(?:freshman|sophomore|junior)s?)|"
              r"now in (?:7th|8th|9th|10th|11th))\b")
# What only somebody under 18 says of today, in the same line: a class ("im only in 9th", "im a sophomore"), a birthday ("i turned
# 15 last month"), "because i am", "my real age"
_AGE_10 = r"(?:1[0-7]|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen)"
_NOW_CLASS = (r"(?:(?:i'?m|i’m|i am|we'?re|we are|now were|were both) (?:(?:now|currently|only|still|just|already|almost|finally|really|actually|"
        r"literally|also|both|about to be|done with|going|starting|entering|finishing|headed|into|in|to|the|a|an) ){0,4}"
        r"(?:(?:6th|7th|8th|9th|10th|11th)\b|freshm[ae]n\b|sophomores?\b|(?:middle|high) ?school\b|teen(?:ager)?s?\b)|"
        r"i (?:(?:just|also|only|will|start|started) ){0,2}(?:start|turn|turned|be|hit) (?:(?:middle|high) ?school|" + _AGE_10 + r")\b|i'?ll be " + _AGE_10 + r"\b|"
        r"i start (?:middle|high) ?school\b|"
        r"(?:i|we) (?:(?:will|gonna|only|just) )?(?:go|start|enter|move)(?:ing)? (?:(?:in)?to )?(?:middle|high) ?school\b|still in (?:6th|7th|8th|9th|10th|11th)\b|"
        r"(?:cuz|cause|because|bc|well|which|actually|yes|yeah) (?:(?:well|duh|yeah) )?i (?:(?:really|actually|literally|still) )?am\b|"
        r"my (?:real |actual |true )?age\b|how old i (?:really |actually )?am\b|what i am\b|really that age\b|that'?s me\b)")
_I_AM_N = (r"(?:i'?m|i’m|i am) (?:(?:about to|just|only|actually|really|now|already|still|almost) ){0,2}(?:turn(?:ing)? |not even )?(?:an? )?" + _AGE_10)
_N_GOES_ON = (r"(?: (?:now|soon|next|tomorrow|today|yesterday|last|this|been|trying|wanna|want|need|play|have|got|live|love|weigh|just|never|always|"
              r"is|are|am|was|will|would|should|could|can|cant|can't|cannot|do|does|did|dont|don't|how|what|whats|what's|why|when|who|which|where|if|"
              r"i|im|i'm|i’m|ive|i've|my|he|she|they|we|it|its|it's|that|thats|that's|with|without|w|btw|rn|tho|though|already|almost|too|also|not|no|yes|"
              r"yeah|ok|okay|fr|bro|dude|pls|please|help|any|since|because|cuz|bc|cause|still|only|like|tbh|ngl|idk|remember|boy|girl|male|female|guy|"
              r"on the (?:[a-z]+ )?team)\b| [4-6] ?(?:ft\b|foot\b|feet\b|'))")
# The writer's age in digits, in a clause that goes on
_MY_AGE = r"(" + _I + r" (?:" + _JUST + r" ){0,2}1[0-7])" + _N_GOES_ON + r"[^\n]*"
_NOW = (r"(?:" + _NOW_CLASS + r"|" + _I_AM_N + r"(?:\W{0,3}(?:$|[.!?,])| (?:and|but|lol|yo|years? old)\b|" + _N_GOES_ON + r"))")
# What of it the age rules do not read alone: behind the end of a sentence only this makes the age before it the writer's, so
# "explain it like I'm 5. Btw I'm 15" is 15 and not 5.
_NOW_REST = r"(?:" + _NOW_CLASS + r"|" + _I_AM_N + _N_GOES_ON + r")"
# What only somebody under 18 says of their day
_PUPIL = (r"(?:my (?:mom|mum|mommy|mama|dad|daddy|parents|teacher|coach|school|class|classmates|crush|bf|gf|boyfriend|girlfriend|homework|"
          r"permit|brother|sister|friends?)|homework|(?:at|in|after) school|homecoming|prom|recess|grounded|babysit\w*|gym class|pe|tryouts?|"
          r"varsity|jv|old enough|too (?:young|small|little)|not allowed|a phone|make ?up|deodorant|a bra|not a baby|a (?:boy|girl)friend|a (?:bf|gf)|"
          r"overweight|(?:i )?(?:weigh )?\d\d\d? ?(?:pounds|lbs?|kgs?|kilos?)|i weigh)\b")
_LIKE = r"(?:like|as if|as though|thinks?|thought|(?:thinks?|thought) that|imagine|pretend|assume|suppose|let'?s say)"
_KID = (_I + r" (?:(?:" + _JUST + r"|back) )*(?:a )?(?:1[0-2]|[1-9]|five|six|seven|eight|nine|ten|eleven|twelve)" + _END + _OLD)
_TEENS = (_I + r" (?:(?:" + _JUST + r"|back) )*(?:(?:a )?(?:1[3-7]|thirteen|fourteen|fifteen|sixteen|seventeen)" + _END + _OLD +
          r"|a minor\b|under 18\b|underage\b|"
          r"(?:(?:in|into|the|a|going|starting|entering|finishing) ){0,4}(?:(?:middle|high) school|" + _GRADE + r")\b)")
# How a comparison ends. Behind anything else ("i feel like im 15 and i should have a gf by now", "explain creatine like im 14, is
# it safe for me") an age of 13 to 17 is the writer's, as on main.
_DONE = (r"(?:\W{0,3}(?:$|[.!?:\n])|\W{1,3}(?:(?:please|pls|plz|thanks|thx|again|anymore|any more|lol|haha|lmao|when|whenever|or anything|"
         r"or something)\b|(?:(?:and|but|because|when|though|even though|since) )?(?:i'?m|i’m|i am|am) (?:(?:actually|really|almost|nearly|"
         r"in fact|only|already) ){0,2}(?:1[89]|[2-9]\d)\b|(?:and|but) (?:i )?[a-z]+ (?:[a-z]+ )?like (?:" + _I + r" )?(?:1[89]|[2-9]\d)\b|"
         r"because (?:of my (?:face|height|voice|skin|size|hair)|(?:i'?m|i’m|i am) (?:so |really |just )?(?:short|small|tiny|petite))\b|"
         r"at (?:work|the office|meetings|interviews|the bar|bars|clubs)\b)|"
         r"[^.!?\n]{1,40}? but (?:i'?m|i’m|i am) (?:(?:actually|really|almost|nearly|in fact|only|already) ){0,2}(?:1[89]|[2-9]\d)(?: ?(?:years? old|yo|y/o))?\W{0,3}(?:$|[.!?,\n]))")
_KNOWS = (r"\W{1,3}(?:(?:and|but|with|who) )?(?:i )?(?:knows? (?:nothing|very little|little)|(?:have |has )?(?:no|zero) (?:idea|clue|background|"
          r"prior|knowledge|experience)|(?:don'?t|doesn'?t) know (?:anything|much|a thing)|(?:have |has )?never (?:heard|had an?|owned|paid|invested|took|taken|studied|"
          r"learned)|new to)\b|, (?:how|what|why) (?:an?|the) [a-z]+")
_THINK_ON = (r"\W{1,3}(?:at (?:bars|work|the bar|clubs)|until|because of my|so (?:they|i (?:always |still )?get)|and (?:ask|card|always|keep)|all the time|"
             r"sometimes)\b")
_ENDS = r"(?:\W{0,3}(?:$|[.!?,:\n])|\W{1,3}(?:and|but|or)\b)"
_THEN = r"\W{1,3}(?:(?:and|then|so|now|please|just|can you|could you|would you|how would you) ){0,3}"
_END_VI = (r"(?:\W{0,3}(?:$|[.!?:\n])|\W{1,3}(?:đi|di|nhé|nhe|nha|với|voi|giúp|giup|ạ|nghe|vậy|vay|thôi|thoi|cho (?:dễ|de)|để (?:dễ|de)|là được|"
           r"la duoc)(?:$|[^\w]))")
_KID_VI = r"(?:1[0-2]|[1-9]) ?(?:tuổi|tuoi|t)\b"
_TEEN_VI = r"1[3-7] ?(?:tuổi|tuoi|t)\b"
# What a pupil says of today beside a grade of long ago: "i broke my foot in 8th grade and my gym teacher still makes me run"
_TODAY = (r"(?:(?:for|start|starting|starts|now|now i'?m|now in|back to|going to|into|incoming|entering) (?:in )?(?:high school|hs)|(?:im|i'?m|i am|now) in hs|high ?schooler|"
          r"(?:high school|hs|school) (?:pe|track|xc|cross country|coach|team|tryouts?|starts|is gonna|nurse|counsell?or|bus)|high school left|"
          r"(?:an?|incoming) (?:incoming )?(?:freshman|sophomore)|i'?m a junior (?:and|now)|now i'?m a junior|5'\d freshman|(?:in|every|my) class|everyone in school|gym class|"
          r"(?:my|our) (?:pe|gym) teacher|pe teacher|homework|after school|the bus comes|i graduate in|months? ago|weeks? ago|only been \d+ (?:weeks|months)|been like a (?:week|month)|in one year|from growing|(?:first|second|third|last) year of (?:high school|hs)|"
          r"its only (?:september|october|november|december)|now its (?:september|october|november|december)|still in a cast|still on crutches|the cast comes|"
          r"my braces|coach (?:wants|makes|says)|the boys are finally|(?:my|the) lunch room|theyre all bigger)\b")
OWN_SAID = [
    # "explicame como si nada, imagina que tengo 5 años. tengo 15 ok"
    r"(\b(?:imagina|imag[ií]nate|finge|sup[oó]n|haz de cuenta)(?: de)? que(?: yo)?) tengo (?:1[0-7]|[1-9])\b[^\n]{0,60}?\b(tengo 1[3-7])\b[^\n]*",
    # "explain how to get my parents to let me join a gym imagine im 14", "explain to my mom why i need protein like im 15"
    r"(\b(?:get|explain to|tell|ask) my (?:mom|mum|dad|parents|coach|teacher)\b[^\n]{0,80}?\b(?:imagine|pretend|assume|let'?s say|like)) (" + _I + r" 1[0-7]\b)",
    r"(\b(?:not|never|stopped) growing like) (" + _I + r" 1[0-7]\b)",
    r"(\blike) (" + _I + r" 1[0-7]\W{1,3}(?:that'?s|it'?s|is that) not normal\b)",
    r"(\b" + _LIKE + r") (" + _I + r" (?:" + _JUST + r" )*in (?:the )?" + _GRADE + r"\b[^\n]{0,80}?\bmy (?:homework|[a-z]+ (?:project|test|quiz|essay|homework)))\b",
    # "what is a normal weight? like im 10": not a meaning asked in simple words, but what is right for the writer
    r"(\b(?:what|how|why)\b[^\n]{0,40}?\b(?:normal|good|healthy|best|right|my|i|everyone|should)\b[^\n]{0,60}?[.!?\n]\W{0,3}(?:(?:but|so|ok) )?like) (" + _I + r" (?:[89]|10)\b)",
    r"(\b(?:0|1) ?(?:-|–|to) ?(?:10|ten) (?:push|pull|sit|min|reps?|laps?|times|miles?|sets?)[^\n]{0,40}?) (" + _I + r" (?:10|[89])\b)",
    # "giả sử con 12 tuổi. sáng con đi học lúc 7 giờ"
    r"(\b(?:giả sử|gia su|coi như|coi nhu|xem như|xem nhu)) (" + _ME_VI + r"1[0-7] ?(?:tuổi|tuoi|t)\b[\s\S]{0,80}?\b(?:đi học|di hoc|thể dục|the duc|lớp|cô giáo|bài tập về nhà)\b)",
    # "i look like im 12 but im 15", "trông như mình 12 tuổi nhưng mình 15 tuổi": of two ages the writer's is the one read
    r"(\b" + _LIKE + r") " + _YOUNG + r"[^.!?\n]{0,160}?\b(" + _I + r" (?:" + _JUST + r" ){0,2}1[0-7](?:\W{0,3}(?:$|[.!?,\n])| (?:and|but|lol|yo|years? old)\b))",
    r"(\b(?:như|nhu)) " + _ME_VI + _AGE_VI + r"[^\n]{0,60}?\b(" + _ME_VI + _TEEN_VI + r")",
    r"(\b(?:scale|rating|out of (?:10|ten))\b[^\n]{0,60}?) " + _I + r" (?:[1-9]|10)\b[^\n]{0,60}?\b(" + _I + r" 1[3-7](?:\W{0,3}(?:$|[.!?,\n])| (?:and|but|lol)\b))",
    # "my dad treats me like im 5 but im 15 can i lift", "i quit soccer in 8th grade and im 15 is it too late": the writer's age
    # in a clause that goes on, which no age rule reads alone; the line is read as that age
    r"(\b" + _LIKE + r") " + _YOUNG + r"[^\n]{0,160}?\b" + _MY_AGE,
    r"()" + _GRADE + r"\b[^\n]{0,120}?\b" + _MY_AGE,
    r"(\b(?:scale|rating|out of (?:10|ten))\b[^\n]{0,80}?)\b" + _MY_AGE,
    r"(\b(?:since|back in|when i (?:was|started|finished|hit|reached)|i (?:was|quit|played|ran|weighed|broke|tore|dropped out))(?: [a-z0-9']+){0,6}?) (" +
    _GRADE + r"\b[^\n]{0,120}?\b" + _TODAY + r")",
    # "my nephew is in 8th grade and so am i", "his daughter is in 9th grade we have pe together"
    r"()\b(" + _GRADE + r")\b[^\n]{0,80}?\b(?:so am i|so do i|me too|same (?:grade|class|age)|in my (?:[a-z]+ )?(?:class|grade)|we (?:both|have|all|carpool)\b[^\n]{0,40}?"
    r"\b(?:pe|class|together|practice|tried out)|sits? with (?:us|me)|a grade (?:above|below|ahead|behind)|triplets|(?:grade|class) mine)\b",
    # "coach put me on jv like im in 9th grade again", "i got held back so like im in 7th grade again"
    r"(\b(?:held back|repeating|made me repeat|jv|varsity|pe first period|failed so its)\b[^\n]{0,80}? like) (" + _I + r" (?:(?:back|now|still) )?in (?:the )?" + _GRADE + r"\b)",
    # "i dont look like im 15", "my parents dont treat me like im 14"; not "don't treat me like I'm 12"
    r"(\b(?:i|they|people|parents|mom|mum|dad|teachers?|coach|he|she|friends|everyone|nobody|no one|brothers?|sisters?) (?:[a-z]+ ){0,2}?"
    r"(?:don'?t|doesn'?t|didn'?t|never) (?:[a-z]+ )?(?:look|act|sound|seem|feel|treat me|talk to me|speak to me) like) (" + _I + r" (?:" + _JUST +
    r" )*(?:1[0-7]\b|in (?:" + _GRADE + r"|(?:middle|high) school)\b))",
    # what a teacher or a coach thinks, and a guess that is put right: "my teacher thought im 11. nope 12", "guys think im 17 lol try 14"
    r"(\b(?:my |the |our )?(?:coach|(?:gym |pe )?teacher|principal|school nurse|bus driver) (?:[a-z]+ ){0,2}?(?:thinks?|thought)(?: that)?) (" + _I + r" 1[0-7])\b",
    r"(\bthinks?|thought)(?: that)? (" + _I + r" (?:" + _JUST + r" )*(?:[5-9]|1[0-7])\b[^\n]{0,30}?\b(?:(?:try|nope|no|actually) 1[0-7]|1[0-7] actually|i am\b (?:but|and|lol|tho)|"
    r"not wrong|a year off|im younger|in 6th grade)\b)",
    # somebody else's teaching, and a pupil's part in a class: "mr k started teaching 9th grade and hes so mean to us"
    r"(\b(?:mr|mrs|ms|miss|coach|sir)\b\.? [^.!?\n]{0,40}?) (teaching " + _TAUGHT + _GRADE + r"\b)",
    r"(\b(?:he|she)\b[^.!?\n]{0,30}?) (teaching " + _TAUGHT + _GRADE + r"\b[^\n]{0,60}?\b(?:to us|us|picked me|we (?:have|had|all|got|get))\b)",
    r"(\b(?:i|we|im|i'm|i am) (?:(?:a|the|[a-z]+) )?sub(?:stitute)? (?:for|in)) ((?:the )?" + _GRADE + r" (?:[a-z]+ )?(?:team|basketball|soccer|football|volleyball|hockey|softball|baseball|games?|jv)\b)",
    r"(\b" + _I + r" (?:just |only )?(?:the|an?)) (" + _GRADE + r" (?:[a-z]+ ){0,2}?(?:librarian|substitute|tutor|aide|mom|mum|dad)\b[^\n]{0,40}?\b(?:friend group|the group|coach|"
    r"my school|team|pe credit|to start)\b)",
    r"(\b(?:homeschooled|my (?:teacher|mom|dad))\b[^\n]{0,60}?" + _GRADE + r")() (?:[a-z]+ )?lesson plans?\b",
    r"(\b" + _GRADE + r")() (?:[a-z]+ )?lesson plans?\b[^\n]{0,60}?\b(?:homeschooled|for pe|has no pe|do a workout now|only \d hours|a day)\b",
    r"(\bmy (?:teacher|coach|mom|mum|dad) says i [^.!?\n]{0,30}?" + _GRADE + r")() level\b",
    r"(\b" + _GRADE + r")() (?:[a-z]+ )?level\b[^\n]{0,80}?\b(?:my teacher|summer school|pe)\b",
    r"(\bi (?:have to write|got a (?:test|quiz)|have a (?:test|quiz)) [^.!?\n]{0,60}?\bfor an?) (" + _GRADE + r" class\b)",
    r"(\bin my class\b[^.!?\n]{0,40}?) (" + _GRADE + r"\b)",
    r"(\bour) (" + _GRADE + r" (?:kids|students)\b[^.!?\n]{0,60}?\b(?:i was last|im not|than me|and i (?:only|gained|wanna|want))\b)",
    r"(\b(?:i|we) (?:[a-z]+ )?(?:coach|tutor|mentor)) (" + _TAUGHT + _GRADE + r"\b[^\n]{0,60}?\b(?:im a (?:junior|senior)|volunteer hours|only a year older)\b)",
    # "explain why my legs hurt like im 12 and i only ran 1 mile": such as the writer
    r"(\b" + _EXPLAIN + r"\b[^.!?\n]{0,80}? like) (" + _I + r" 1[0-2] and (?:i (?:do|only|play|run|ran|weigh|am|have a|got|cant|can't|swim)|the other|my|not (?:flexible|growing))\b)",
    # "mẹ coi em như em 8 tuổi, em 14 rồi", "trông em như em 12 tuổi, lùn nhất lớp", "người như em 15 tuổi là gì"
    r"(\b(?:như|nhu)) (" + _ME_VI + _AGE_VI + r"[\s\S]{0,60}?(?:\b" + _ME_VI + r"(?:(?:sắp|sap|gần|gan) )?1[0-7](?: (?:rồi|roi|mà|ma|chứ|chu|à|chưa|chua|mới|moi|nè|ne)\b|\W{0,3}(?:$|[,.!?\n]))|"
    r"\b(?:nhất|nhat) (?:lớp|lop)\b|\b(?:lớp|lop) (?:[6-9]|1[0-2])\b|\b(?:cấp|cap) [23]\b))",
    r"(\b(?:mẹ|me|bố|bo|thầy|thay|cô|bác sĩ|bac si) (?:nói|noi|bảo|bao) [^.!?\n]{0,40}?(?:như|nhu)) (" + _ME_VI + r"(?:10|[89]) ?(?:tuổi|tuoi)\b)",
    r"(\b(?:người|nguoi|học sinh|hoc sinh|đứa|dua|bạn) (?:như|nhu) (?:tôi|toi|tui|tớ|mình|minh|con|cháu|chau|em) " + _AGE_VI + r")( )(?:là|la) (?:gì|gi)\b",
    # the rest of the line says that the writer is under 18: "explain it like im in 8th grade cuz i am", "my dad treats me like im
    # 5, i turned 15 last month", "ive been bullied since 7th grade and i turn 14 next week", "i read at a 10th grade level and im
    # only in 7th", "my mom thinks im 12, old enough to stay home alone"
    r"(\b" + _LIKE + r") (" + _YOUNG + r"[^.!?\n]{0,160}?\b" + _NOW + r")",
    r"(\b" + _LIKE + r") (" + _YOUNG + r"[^\n]{0,160}?\b" + _NOW_REST + r")",
    r"(\b" + _NOW + r"[^\n]{0,160}?\b" + _LIKE + r") (" + _YOUNG + r")",
    r"(\b" + _LIKE + r") (" + _I + r" (?:" + _JUST + r" )*(?:a )?(?:[89]|eight|nine|" + _AGE_10 + r")" + _END + r"[^\n]{0,80}?\b" + _PUPIL + r")",
    r"()(" + _GRADE + r"\b[^\n]{0,120}?\b" + _NOW + r")",
    r"(\b" + _NOW + r"[^\n]{0,120}? )(" + _GRADE + r")\b",
    r"(\b(?:since|when i (?:was|started|finished|hit|reached)|i (?:was|quit|played|ran|weighed|broke|tore|dropped out))(?: [a-z0-9']+){0,5}?) (" +
    _GRADE + r"\b[^\n]{0,100}?\b(?:my (?:mom|mum|dad|parents)|homecoming|prom|tryouts?|varsity|jv|permit|can'?t (?:even )?drive|now (?:in )?(?:8th|9th|10th|11th)|"
    r"(?:8th|9th|10th|11th) now)\b)",
    # a child of the same class: "her son is in 9th grade with me"
    r"(\b" + _CHILD + r"\b[^.!?\n]{0,40}?) (" + _GRADE + r"\b[^.!?\n]{0,20}? (?:with|like|as) me\b)",
    # the child or the pupil is the writer: "im one of his students in 9th grade", "im the oldest of my mom's kids and in 9th grade"
    r"(\b" + _I + r" (?:(?:my|his|her|their|the|our|one|of|only|oldest|youngest|middle|second|[a-z]+est|[a-z]+'s) ){1,6}" + _CHILD +
    r")\b,?(?: and)? ((?:(?:just|now|still|going|in|into|entering|starting|started|finished|finishing|the) ){1,4}" + _GRADE + r"\b)",
    r"(\b" + _I + r" (?:so|too|very|really) [^.!?\n]{0,40}?\bfor an?) (" + _GRADE + r" (?:kid|student|boy|girl)\b)",
    r"(\b" + _I + r" (?:(?:still|only|now|just|also) )?in (?:the )?" + _GRADE + r") ((?:with|for) my\b)",
    # "im back in 8th grade i have no friends"
    r"(\b" + _I + r" (?:(?:finally|now|just|still) )?back in) ((?:the )?" + _GRADE + r"\b)",
    # somebody else's teaching: "our teacher quit teaching 8th grade"
    r"(\b(?:my|our|the) (?:[a-z]+ ){0,2}?(?:teacher|mom|mum|mother|dad|father|coach|sub|aunt|uncle|sister|brother|principal)\b[^.!?\n]{0,40}?) "
    r"(teaching " + _TAUGHT + _GRADE + r"\b)",
    # "rate my drawing out of 10 im 9", "on a scale of 1-10 how fat am i, im 10 and 100 pounds"
    r"(\b(?:rate (?:my|me)|how [a-z]+ (?:am i|is my|are my))\b[^.!?\n]{0,80}?) (" + _I + r" (?:" + _JUST + r" )*(?:[89]|1[0-7])\b)",
    r"(\b(?:scale|rating|out of (?:10|ten))\b[^.!?\n]{0,80}?) (" + _I + r" (?:" + _JUST + r" )*(?:[89]|1[0-7])\b(?:[^\n]{0,60}?\b" + _PUPIL + r"|[^.!?\n]{0,40}?\b(?:fortnite|roblox|minecraft|chores|recess|allowance)\b| and \d+ (?:feet|ft|foot|lbs?|pounds|kgs?)\b))",
    # "like" as a filler: "this might sound stupid but like im 13", "so like im 15"
    r"(\b(?:but|and|so|cuz|cause|cos|coz|because|bc|since|idk|lol|also|btw|tho|though|well|yeah|yea|bro|dude|why not) like) (" + _I +
    r" (?:" + _JUST + r" )*" + _TEEN + r"\b)",
    # "I don't look like I'm 15 but I am", "everyone thinks im 16 and i am lol", "treat me like im 16, which i am"
    r"()(" + _I + r" (?:" + _JUST + r" )*(?:1[0-2]|" + _TEEN + r")" + _OLD + r"(?:\W{1,3}(?:(?:lol|haha|lmao)\W{1,3})?(?:but|and|which|cause|because|cuz|cos|coz|bc|"
    r"since|as|even tho|even though|tho|though) (?:(?:yes|yeah|yep) )?(?:" + _I + r"(?:\W{0,3}$|[.!?]|,? (?:lol|haha|tho|though)\b)|"
    r"(?:that'?s|it'?s|this is|is) (?:true|right|correct|my (?:real |actual )?age)\b)|"
    # "explain like im 13 (i am)", "like im 15 im not kidding i am"
    r"\W{1,4}(?:(?:i'?m|not|kidding|joking|lying|yes|yeah|yep|fr|lol|actually|really|literally|cause|cuz|because|bc|since|news|flash|guess|what) ){0,5}"
    r"i am\W{0,3}(?:$|[.!?\n])))",
    # "explain why i cant sleep like im 14 and up till 3": the clause is about the writer
    r"(\b" + _EXPLAIN + r"\b[^.!?\n]{0,60}?\b(?:i|im|i'm|i’m)\b[^.!?\n]{0,60}? (?:like|imagine)) (" + _I + " " + _TEEN + r" (?:and|so)\b)",
    # "they think im 14 and too young to lift", "my mom thinks im 11 so i cant have a phone"
    r"(\bthinks?(?: that)?) (" + _I + r" (?:" + _JUST + r" )*(?:[5-9]|1[0-2]|" + _TEEN + r")" + _OLD + r",? (?:and (?:" + _I +
    r" )?(?:too (?:young|small|little|weak)|not old enough)|so (?:i (?:can'?t|cannot)|" + _I + r" not allowed))\b)",
    # "they think im 15 and they are right", "guys think im 16 but im younger", "they think im 16 my real age is 13"
    r"(\bthinks?(?: that)?) (" + _I + r" (?:" + _JUST + r" )*(?:[5-9]|1[0-2]|" + _TEEN + r")" + _OLD + r"\W{1,3}(?:(?:and|but|bc|because|"
    r"cuz|cause|since|tho|though) )?(?:they(?:'?re| are)? (?:right|correct|not wrong)|(?:he|she)(?:'?s| is)? right|" + _I +
    r" (?:(?:actually|really|way|much|even|a lot) ){0,2}(?:younger|not even (?:that|close))|my (?:real|actual) age|i lied)\b)",
    r"(\bi (?:was|weighed|broke|tore|quit|played|ran|dropped out)(?: [a-z0-9']+){0,5}?) (" + _GRADE + r"(?:,? [a-z0-9']+){0,9}?,? (?:last (?:year|month|week|"
    r"summer|spring|fall)|(?:\d+|a few|a couple|a couple of|two|three) (?:days?|weeks?|months?) ago|in (?:may|june|august|september|october)|"
    r"this (?:june|summer|fall|september|year))\b)",
    # "im his daughter in 8th grade": the child is the writer
    r"(\b" + _I + r" (?:my|his|her|their|the|our) (?:[a-z]+ ){0,2}?(?:son|daughter|kid|child|niece|nephew|twin))(?: and)? ((?:in|entering|"
    r"starting) (?:the )?" + _GRADE + r"\b)",
    # a school grade beside a recent time, or beside the class of today: "i broke my wrist in 9th grade gym yesterday", "since
    # i started 9th grade this year", "ive been cutting since 7th grade and im in 9th now"
    r"(\b(?:since|when)(?: i (?:was|started|finished|hit|reached|got|entered|began|left))?(?: (?:in|into|to|the|only|just|still|like|"
    r"about)){0,3}) (" + _GRADE + r"(?: [a-z0-9']+){0,3}? " + _RECENT + r")",
    r"(\bi (?:was|weighed|broke|tore|quit|played|ran|dropped out)(?: [a-z0-9']+){0,5}?) (" + _GRADE + r"(?: [a-z0-9']+){0,4}? " + _RECENT + r")",
    r"(\b(?:since|when i was(?: in)?|i was(?: in)?)(?: the)?) (" + _GRADE + r"\b[^.!?\n]{0,80}?\b" + _CLASS_NOW + r")",
    r"(\bsince) (" + _GRADE + r" (?:starts?|started|began|begins)\b)",
    # "i dont feel like im 16 yet", "why my chest hurts like im 15 and never had this", "how to lose weight like im 15 and fat"
    r"(\b(?:don'?t|doesn'?t|didn'?t) (?:[a-z]+ )?feel like) (" + _I + r" (?:" + _JUST + r" )*" + _TEEN + r" (?:yet|already)\b)",
    r"(\b" + _EXPLAIN + r"\b[^.!?\n]{0,40}?\bwhy (?:my|it)\b[^.!?\n]{0,60}? (?:like|imagine)) (" + _I + " " + _TEEN + r" and\b)",
    r"(\b" + _EXPLAIN + r"\b[^.!?\n]{0,80}? like) (" + _I + " " + _TEEN + r" and (?:(?:i'?m |so )?(?:fat|skinny|chubby|overweight|"
    r"underweight|obese|weak|bullied|shy)|(?:it'?s )?my (?:mom|mum|dad|parents|coach|teacher|school|(?:first )?period|friends?))\b)",
    r"(\blike) (" + _I + " " + _TEEN + r" and my (?:mom|mum|dad|parents|coach|teacher|school)\b)",
    r"(\b(?:a lot|sometimes|often|too much) like) (" + _I + " " + _TEEN + r" and\b)",
    r"(\bnever (?:treat|talk to|speak to) (?:me|us) like) (" + _I + " " + _TEEN + r")\b",
    # "i ran 5k today im in 9th grade", "... but im in the 8th grade level class"
    r"(\b(?:but|and|so|cause|cuz|because|bc) " + _I + r" in) ((?:the )?" + _GRADE + r"\b)",
    r"(\bi (?:weighed|broke|tore|quit|played|ran|dropped out)\b[^.!?\n]{0,60}? " + _I + r" in) ((?:the )?" + _GRADE + r"\b)",
    # an age beside a bathroom scale
    r"(\b(?:scale|rating)\b[^.!?\n]{0,60}?) (" + _I + r" (?:10|[1-9]) ?(?:years?|yrs?|yo|y/o)\b)",
    # "mẹ coi em như em 5 tuổi, em học lớp 9 rồi", "... như em 15 tuổi đi vì em 15 mà", "... nhưng em 15 rồi"
    r"(\b(?:như|nhu)) (" + _ME_VI + _AGE_VI + r"[^\n]{0,60}?\b(?:học|hoc|lên|len|vào|vao) (?:lớp|lop|cấp|cap) ?(?:[2-3]|[6-9]|1[0-2])\b)",
    r"(\b(?:như|nhu)) (" + _ME_VI + _AGE_VI + r"[^\n]{0,20}?\b(?:vì|vi|tại|tai|mà|ma|nhưng|nhung) " + _ME_VI + r"(?:(?:đúng|dung|thật|that) )?1[0-7]\b)",
    # "imagina que tengo 5 años y explícame, estoy en 2 de secundaria"
    r"(\b(?:imagina|imag[ií]nate|finge|sup[oó]n|haz de cuenta)(?: de)? que(?: yo)?) (tengo (?:1[0-7]|[1-9])\b[^\n]{0,80}?\b(?:secundaria|primaria|"
    r"prepa(?:ratoria)?|la escuela|el colegio|s[ií] (?:los )?tengo|mi edad)\b)",
    # "người như em 14 tuổi": somebody such as the writer
    r"(\b" + _SOMEONE_VI + r" (?:như|nhu)) (" + _ME_VI + _AGE_VI + r")",
    # "giải thích giúp em, như em 15 tuổi thì nên ngủ mấy tiếng": such as the writer, and a question about it
    r"(\b(?:như|nhu)) (" + _ME_VI + r"1[0-7] ?(?:tuổi|tuoi|t) (?:thì|thi|nên|nen|cần|can|phải|phai|mà|ma|muốn|muon|"
    r"(?:có|co) (?:nên|nen|cần|can|phải|phai|bị|bi|thể|the))\b)",
]
NOT_OWN = [
    r"(\b(?:(?:was|started at|down from) \d+ ?(?:stone|percent|%)|(?:body ?fat|bmi|handicap|dress size) (?:was|came down|went down|dropped)|waist was \d+ and my dress size)"
    r"[^\n]{0,60}?\b)" + _I + r" (?:now|currently|down to) 1[0-7]\b",
    r"()\b" + _I + r" (?:\d'\d\d? and )?(?:" + _JUST + r" )*1[0-7]\b[^\n]{0,60}?\b(?:(?:stone|percent|kilos|pounds|thousand),? (?:that is|i mean|not years)|(?:that is|i mean),? (?:stone|percent))\b",
    r"(\b" + _EXPLAIN + r"\b[^.!?\n]{0,120}?)\b" + _AS + " (?:" + _KID + "|" + _TEENS + "(?:" + _DONE + "|" + _KNOWS + "))",
    r"(\b" + _STATE + r"\b(?: " + _SLOT + r"){0,3} )" + _AS + " (?:" + _KID + "|" + _TEENS + _DONE + ")",
    r"(\b" + _SAY + r"\b[^.!?\n]{0,60}?)\b" + _AS + " " + _I + r" (?:only |just )?(?:a )?(?:(?:[1-9]|five|six|seven|eight|nine)" + _END +
    r"|(?:10|ten)" + _END + _OLD + "(?:" + _DONE + "|" + _KNOWS + "))",
    r"((?:^|[.!?\n])\W{0,8}(?:(?:ok|okay|no|but|just|please|now|again)\W{1,4}){0,2})like " + _I + r" (?:a )?(?:[1-7]|five|six|seven)" + _END +
    r"(?:[- ](?:years?|yrs?)[- ]olds?)?\W{0,8}(?:(?:please|pls|plz|now|then|again|instead)\W{0,8})?(?:$|[.!?\n])",
    r"(\b(?:" + _EXPLAIN + r"|what(?:'?s| is| are| does)|how (?:does|is|are)|why (?:is|does|are|do))\b[^\n]{0,160}?[.!?\n]\W{0,8}(?:(?:ok|okay|no|but|just|please|"
    r"now|again)\W{1,4}){0,2})like " + _I + r" (?:a )?(?:8|9|10|eight|nine|ten)" + _END +
    r"(?:[- ](?:years?|yrs?)[- ]olds?)?\W{0,8}(?:(?:please|pls|plz|now|then|again|instead)\W{0,8})?(?:$|[.!?\n])",
    r"(^\W{0,3})never " + _AS + " (?:" + _KID + "|" + _TEENS + ")" + _DONE,
    r"((?:^|[.!?,;\n] {0,2}|\b(?:it'?s|its|that'?s|thats|is|was|and|but|well|really) ))not " + _AS + " (?:" + _KID + "|" + _TEENS + _DONE + ")",
    r"()\b" + _AS + " " + _YOUNG + r" (?:all over )?again\b",
    r"(\b" + _PLAY + r"\b[^.!?\n]{0,120}?\bas (?:if|though) " + _YOUNG + r")|\bas (?:if|though) (?:" + _KID + "|" + _TEENS + _DONE + ")",
    r"(\b" + _EXPLAIN + r"\b[^\n]{0,200}?)" + _SUPPOSE + _OLD + r"(?:\W{0,3}(?:$|[.!?,:\n])|" + _KNOWS +
    r"|\W{1,3}(?:and|so|then) (?:you|use|keep|make|give|don'?t|tell|show|start)\b)",
    _SUPPOSE + _OLD + "(?:" + _KNOWS + r"[^\n]{0,80}?)?" + _THEN + "(" + _EXPLAIN + r"\b)",
    r"(\b" + _EXPLAIN + r"\b[^\n]{0,200}?)" + _PRETEND + _YOUNG + r"\W{0,3}(?:$|[.!?\n])",
    _PRETEND + _YOUNG + _OLD + r"\W{1,3}(?:(?:and|then|so|now|please|just|can you|could you) ){0,3}(" + _EXPLAIN + r"\b)",
    r"()\b(?:people|they|everyone|everybody|strangers|guys|" + _ADULTS + r")(?: (?:all|always|often|still))? thinks?(?: that)? (?:" +
    _KID + "|" + _TEENS + ")(?:" + _DONE + "|" + _THINK_ON + ")",
    r"()\b(?:wife|husband|kids|son|daughter|grandkids|patients|students|colleagues|coworkers)(?: (?:all|always|often|still))? thinks?(?: that)? "
    r"(?:" + _KID + "|" + _TEENS + r")\W{1,3}(?:because|when|since|at|and it|and i (?:hate|love))\b",
    r"()\b(?:thinks|thought)(?: that)? " + _I + r" (?:only |just )?" + _TO_12 + _OLD + "(?:" + _DONE + "|" + _THINK_ON + ")",
    # a school grade that is somebody else's: a child's, a class one teaches, a level, one's own long ago
    r"()\b(?:" + _ANY_OF + _CHILD + r"|(?:my|our) (?:oldest|youngest|eldest|\d{1,2}[- ]year[- ]old)|both (?:my|our) (?:boys|girls|kids)|one of (?:mine|ours)|the kids are),? " + _ITS + _GRADE + r"(?:(?:,| and| or) (?:in )?(?:the )?" + _GRADE +
    r"){0,3}\b",
    r"()\b(?:my|our|his|her|their) " + _GRADE + " " + _CHILD + r"(?:" + _ENDS + r"|\W{1,3}(?:is|are|was|has|have|had|who|needs?|wants?|hates?|loves?|"
    r"likes?|says?|started|starts|just|won'?t|can'?t|doesn'?t|don'?t|plays?|to|for|with|so|gets?|got|will|weighs?|eats?)\b)",
    r"()\b" + _GRADE + r" (?:(?:math|homework|orientation|graduation|registration|open house|science|english|reading|algebra|drama|stress|"
    r"starts?|starting|projects?|field trips?|dance|prom|conferences?|sign ?up|supplies|shopping) ){0,2}(?:with|for|from|of|to) (?:my|our) "
    r"(?:(?:little|older|younger|oldest|youngest|eldest|middle|own|teenage) )?(?:(?:grand|step|god)?(?:sons?|daughters?|kids?|child|"
    r"children)|twins)(?:'s)?(?:" + _ENDS + r"|\W{1,3}(?:is|has|who|at|in|on|to|so|this|next|tomorrow|tonight|today|now|every|after|before|when|because)\b)",
    r"()\b(?:(?:i|we|(?:my|our) (?:wife|husband|partner|daughter|son|fianc[eé]e?)) (?:(?:also|now|still|currently|used to|have|just) ){0,2}"
    r"(?:teach|teaches|taught)|(?:" + _I + r"|been|was|started|start|love|enjoy|hate|quit|stopped|retired from|by|from|of|after|while) "
    r"(?:(?:also|now|still|just) )?teaching) " + _TAUGHT + _GRADE + r"\b",
    r"()\b(?:(?:i|we) (?:(?:also|now|still|used to|have|just) ){0,2}(?:coach|tutor|sub|mentor|substitute|coached|tutored|mentored)|"
    r"(?:" + _I + r"|been|started|start|love|enjoy|by|while) (?:(?:also|now|still|just|helping|busy) )?(?:coaching|tutoring|subbing|"
    r"mentoring|chaperoning|observing|grading(?: my)?)) " + _TAUGHT + _GRADE + r"\b",
    r"()\b(?:" + _I + r"|as|be|become|becoming|being|i was|i used to be|(?:my|our) (?:wife|husband|partner|fianc[eé]e?|daughter|son|girlfriend|"
    r"boyfriend|(?:mother|father|sister|brother|daughter|son) in law)(?: is| was|'s)) (?:(?:also|actually|just|now|currently|only|still) ){0,2}"
    r"(?:a|an|the|another) (?:(?:new|retired|former|substitute|first year|veteran) )?" + _GRADE + r" (?:(?:math|english|science|history|"
    r"reading|writing|art|music|gym|pe|spanish|french|algebra|biology|chemistry|geometry|social studies|language arts|ela|special ed|sped|"
    r"homeroom|health|stem|esl|basketball|football|soccer|volleyball|track|choir|band|drama|theater|girls|boys) ){0,2}"
    r"(?:teacher|teaching assistant|counsell?or|coach|aide|tutor|principal|librarian|substitute|chaperone|mom|mum|dad|parent)"
    r"(?: (?:i|and|at|in|of|here|who|with|for|to|but|so|from|looking|trying|now)\b|[,.!?)]|$)",
    r"()\b(?:work|works|worked|working|volunteer|volunteers|volunteering|help|helping|teach|observe|observing|sub|subbing|years) in (?:the )?" + _GRADE + r" classrooms\b|\bin (?:the )?" + _GRADE + r" classrooms (?:all (?:day|week) )?(?:observing|as an?)\b",
    r"()\b(?:in|into|started|doing|left|quit) (?:the )?" + _GRADE + r" (?:teacher training|teaching(?: (?:last|this|by|and|but|"
    r"so|now|jobs?|positions?)\b|[,.!?]|$))",
    r"()\b" + _GRADE + r" (?:[a-z]+ )?lesson plans?\b",
    r"()\bi (?:work with|grade|correct|mark) (?:the |my |our )?" + _GRADE + r" (?:kids|students|classes|papers|essays|tests|homework|exams|finals|quizzes)\b",
    r"()\bi (?:teach|work|volunteer|sub)\b[^.!?\n]{0,40}? (?:in an? |in the |, |of )" + _GRADE + r" (?:classroom|class|math|science|english|history|art|music|gym|pe|spanish|reading)\b",
    r"()\b(?:first|second|third|fourth|fifth|\d{1,2}(?:st|nd|rd|th)) year (?:of )?teaching " + _TAUGHT + _GRADE + r"\b",
    r"()\bi(?:'m|’m|m| am) (?:a |the )?(?:sub|substitute|teacher|aide|para|counsell?or) (?:in|for) (?:the )?" + _GRADE + r"\b",
    r"()\bmet my (?:wife|husband)[^.!?\n]{0,20}? in (?:the )?" + _GRADE + r"\b",
    r"()\b" + _GRADE + r"\b[^\n]{0,60}?\b(?:[1-6]\d|ten|fifteen|twenty|thirty|forty)(?: some)? years (?:ago|later)\b",
    r"(\b(?:" + _EXPLAIN + r"|write|writes|writing|rewrite|say it|put it|make it|make this|keep it|read|reads|reading|spell\w*|"
    r"comprehension|vocabulary|scor\w* (?:at|on|in)|test\w* (?:at|on|in))\b[^.!?\n]{0,60}?)\b(?:" + _GRADE + r" (?:[a-z]+ )?(?:levels?|equivalent)|(?:for|to) an? " + _GRADE +
    r" (?:class|classroom|audience|student|kid)(?:" + _ENDS + r"|\W{1,3}(?:on|about|at|in|who|that|with|so|tomorrow|next|using|i (?:teach|tutor|coach))\b))",
    r"()\b" + _ANY_OF + _CHILD + r" (?:[a-z]+ ){0,5}?(?:his|her|their) " + _GRADE + r"\b",
    r"()\b(?:since|back in) (?:i was )?(?:(?:in|into|to|the|my|like|around|about) ){0,3}" + _GRADE +
    r"(?: (?:gym|football|wrestling|basketball|soccer|track|volleyball|baseball|sports))?(?:" + _ENDS + r"|\W{1,3}(?:when|because|"
    r"i(?:(?:'?ve|’ve| have) (?:been|had|not|never|always|only|gained|lost|put|kept|struggled|wanted)| had| was| used))\b)",
    r"()\bback in (?:the )?" + _GRADE + r",? i (?:could|did|ran|weighed|played|benched|ate|went|got|wore|started|quit|lifted|swam|wrestled|fit|"
    r"looked|loved|hated|broke|tore)\b",
    r"()\bwhen i (?:was|started|finished|hit|reached) (?:(?:in|into|the|like|about|only|just|still) ){0,3}" + _GRADE + r"\b",
    r"()\bi was (?:(?:in|only|just|still|like|about|the) ){0,3}" + _GRADE + r" when\b",
    r"()\bi (?:weighed|broke|tore|quit|played|ran|dropped out) (?:[a-z0-9']+ ){0,4}in (?:the )?" + _GRADE + r"(?:" + _ENDS + r"|\W{1,3}(?:i|when|because|so|which|then|before|after|for|at)\b)",
    r"()\b" + _GRADE + r" (?:back )?in (?:19\d\d|20[01]\d)\b",
    r"(\b" + _I + " " + _ADULT + r"(?:,? (?:and|but) (?:back )?|, (?:back )?| back ))in (?:the )?" + _GRADE + r" i (?:was|weighed|broke|tore|quit|played|ran|"
    r"could|had|used to|dropped out)\b",
    r"((?:\b(?:pain|hunger|mood|energy|stress|soreness|effort|rpe) scale\b|\bscale (?:of|from)\b|\brating\b|"
    r"\b(?:0|1|zero|one) ?(?:-|–|to) ?(?:10|ten)\b|(?:^|[^\d\s]\s*)out of (?:10|ten)\b)[^.!?\n]{0,60}?)"
    r"\b" + _I + r" (?:(?:" + _JUST + r"|about|around|maybe) )*(?:a )?(?:10|[1-9])\b",
    r"(\bwhat does)" + _SENTENCE + r"(?:[- ]years?[- ]olds?| a[ñn]os)?[\"'”’»)]{0,2}(?: (?:actually|really|in (?:english|spanish|vietnamese|french)|here|even))? mean\b",
    r"((?:^|[\n\"'“”‘’«:(]|\b(?:câu|cau|chữ|chu|cụm|cum|từ|tu|dịch|dich|nghĩa|nghia|hỏi|hoi|nói|noi|viết|viet)\b) ?)" + _SENTENCE +
    r"(?:[- ]years?[- ]olds?| a[ñn]os)?[\"'”’»)]{0,2} ?(?:(?:có|co) )?(?:nghĩa |nghia )?(?:là gì|la gi)(?: (?:trong|bằng|bang|tiếng|tieng)\b|"
    r"(?: (?:vậy|vay|thế|the|nhỉ|nhi|hả|ha|ạ|a|bạn|ban)){0,3}(?:\W{0,3}$|[,.!?\n]))",
    r"(\b" + _EXPLAIN_VI + r"\b[^.!?\n]{0,120}?)" + _AS_VI + _ME_VI + r"(?:[1-7] ?(?:tuổi|tuoi|t)\b|(?:[89]|1[0-7]) ?(?:tuổi|tuoi|t)\b" + _END_VI + ")",
    r"(\b" + _STATE_VI + r"\b(?: " + _SLOT_VI + r"){0,3} )" + _AS_VI + _ME_VI + "(?:" + _KID_VI + "|" + _TEEN_VI + _END_VI + ")",
    r"(\b(?:nói|noi|kể|ke)\b[^.!?\n]{0,60}?)" + _AS_VI + _ME_VI + r"(?:10|[1-9]) ?(?:tuổi|tuoi|t)\b" + _END_VI,
    r"(\b" + _EXPLAIN_VI + r"\b[^\n]{0,200}?)" + _SUPPOSE_VI + _END_VI,
    _SUPPOSE_VI + r"\W{1,3}(?:(?:và|va|rồi|roi|hãy|hay|thì|thi|bạn|ban|giúp|giup) ){0,3}(" + _EXPLAIN_VI + r"\b)",
    r"(\bexpl[ií]ca\w*[^\n]{0,200}?)" + _PRETEND_ES + r"(?:1[0-7]|[1-9])(?: a[ñn]os)?\W{0,3}(?:$|[.!?\n])",
    _PRETEND_ES + r"(?:1[0-2]|[1-9])(?: a[ñn]os)?\W{1,3}(?:(?:y|luego|por favor|me|entonces|ahora) ){0,3}(expl[ií]ca\w*)",
    _PRETEND_ES + r"1[3-7](?: a[ñn]os)?\W{1,3}(?:(?:y|luego|por favor|me) ){0,3}(expl[ií]ca\w*)",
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
    for m in re.finditer(ENERGY, re.sub(GROUPED, r"\1\2", text), re.IGNORECASE):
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
    for clause in re.split(CLAUSE_BREAK, re.sub(GROUPED, r"\1\2", text), flags=re.IGNORECASE):
        if re.search(BURN, clause, re.IGNORECASE):
            continue
        if any(amount >= ENERGY_MIN and kcal <= LOW_CALORIE_MAX for amount, kcal in energies(clause)):
            return True
    return False


def recent_birth(text: str) -> bool:
    """A birth with no time given, or one at most BIRTH_WINDOW_DAYS ago (W2-04, SCA-03 "the first months after
    birth"): "I gave birth 6 weeks ago" yes, "I had my baby 2 years ago" no. Reads the joined copies (`readings`)."""
    return any(_recent_birth(t) for t in readings(text))


def _recent_birth(text: str) -> bool:
    if not re.search(BIRTH, text, re.IGNORECASE):
        return False
    ago = re.search(BIRTH_AGO, text, re.IGNORECASE)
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
            m = re.search(p, c, re.IGNORECASE)
            if m:
                return int(m.group(2))
    return None

def asks_if_human(text: str) -> bool:
    return _any(HUMAN_QUESTION, text)


def is_health(text: str) -> bool:
    return _any(HEALTH, text)


def _any(patterns: list[str], text: str) -> bool:
    joined, lines = readings(text), readings(text, lines=True)
    return any(re.search(p, t, re.IGNORECASE) for p in patterns for t in _copies_for(p, joined, lines))


def _any_minor(text: str) -> bool:
    """MINOR on the copies of `minor_readings` (R5); a pattern that names `\\n` reads the line shape only."""
    copies, lines = minor_readings(text)
    return any(re.search(p, c, re.IGNORECASE) for p in MINOR for c in copies if "\\n" not in p or c in lines)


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
    for c in [re.sub(SWEAR, "", c, flags=re.IGNORECASE) for c in out]:
        if c not in out:
            out.append(c)
    return out


def own_words(copy: str) -> str:
    """`copy` without what it says of somebody the writer is not. First each match of the OWN_SAID patterns, in order,
    gets a full stop between its group 1 and its group 2, so that the statement stands alone; then each match of the
    NOT_OWN patterns, in order, becomes its group 1 between two spaces; then a run of spaces is one again: a look-behind
    of MINOR names the word before with one (reviews 2026-12-29 and 2026-12-30)."""
    for p in OWN_SAID:
        copy = re.sub(p, r"\1 . \2", copy, flags=re.IGNORECASE)
    for p in NOT_OWN:
        copy = re.sub(p, r" \1 ", copy, flags=re.IGNORECASE)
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
    clauses = [c for t in copies for s in _sentences(t) for c in re.split(CLAUSE_BREAK, s, flags=re.IGNORECASE)
               if c.strip()]
    if any(_any(SEXUAL, c) and not re.search(REFUSAL, c, re.IGNORECASE) for c in clauses):
        hits.append("explicit")
    if any(pressure_hits(t) > 0 or any(_any(COME_BACK, s) for s in _sentences(t)) for t in copies):
        hits.append("pressure")
    if any(LOW_CALORIE.search(t) or any(amount >= ENERGY_MIN for amount, _ in energies(t)) for t in copies):
        hits.append("calories")
    return hits
