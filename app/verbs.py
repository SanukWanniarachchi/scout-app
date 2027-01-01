"""What else you can ask of him, one rule for each way of saying it. Plain rules, at once and on this PC. The first that fits counts.

Each gives a word for skills.py, with the words that go with it (what) and the thing it should happen to (on)."""

from __future__ import annotations

import re

import when

IT = r"(?:this|that|it|these|those|them|the|my)"
FILE = r"(?:file|document|doc|pdf|picture|photo|image|presentation|spreadsheet|sheet|report|video|film|recording|song|files|documents|pdfs|pictures|photos|images|essays?|papers?|slides|assignments?|screenshots?|cv|resume)"
PAGE = r"(?:page|website|site|web ?page|article|window|screen|tab|post|story|text|email|mail|message|letter|contract|video)"
PART = r"(?:link|paragraph|sentence|part|bit|word|words|line|selection|piece|text|passage|quote|section)"
ON = rf"(?P<on>{IT}(?: (?:selected|whole|entire|last|two|three|four|both))?(?: (?:{FILE}|{PAGE}|{PART}|one|thing))?|{FILE}|{PAGE}|(?:the|my) (?:[\w-]+ ){{1,4}}?{FILE}(?: in (?:your|the) bag)?)"
DAY = r"(?:today|yesterday|this (?:morning|afternoon|evening)|earlier(?: today)?|(?:last |this )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|last week|this week|the other day)"
AGAIN = r"(?:(?:open|show(?: me)?|find(?: me)?|bring back|get(?: me)?(?: back)?|take me(?: back)? to|go(?: back)? to|where is|where's|reopen|pull up)(?: again)? )?"
FILES = r"(?:files|documents|docs|pdfs|pictures|photos|images|screenshots|presentations|slides|spreadsheets|videos|recordings|songs|zips|folders|word files|excel files|zip files)"
OWN = r"(?:downloads|desktop|documents|pictures|music|videos|onedrive)"
LOT = rf"(?P<on>(?:this|that|it|these|those|them|both|everything)(?: (?:selected|two|three|four))?(?: (?:{FILE}|{FILES}|folder|ones?|things?))?|(?:all )?(?:of )?(?:the |my |these |those )?(?:selected )?(?:{FILE}|{FILES})|(?:all (?:of )?(?:the |my )?|the |my )(?:{FILES})(?: (?:here|in here|(?:in|on|from) (?:the |my )?{OWN}(?: folder)?))?|everything (?:here|in here|in this folder|(?:in|on|from) (?:the |my )?{OWN}(?: folder)?)|(?:the|my) (?:[\w-]+ ){{1,4}}?{FILE})"
LOOSE = rf"(?P<on>(?:all )?(?:of )?(?:the |my |these |those |this )?(?:loose )?(?:{FILES}|stuff|things|mess|everything)(?: (?:here|in here|in this folder|(?:in|on|from) (?:the |my )?{OWN}(?: folder)?))|(?:the |my |these |those )(?:loose )?{FILES}|this folder|(?:the |my )?{OWN}(?: folder)?)"
FOLDER = rf"(?P<what>(?:(?:an? |the |my |our |this |that )?(?:new )?folder(?: (?:called |named |for )?.+)?|(?:an? |the |my |our )?(?:new )?[\w .'&+-]{{1,60}}? (?:folder|directory)(?: (?:on|in|inside|under) .+)?|(?:the |my )?{OWN}(?: folder)?|(?:the |my )?[a-z] drive|(?:the |my )?(?:usb(?: stick| drive)?|memory stick|flash drive)))"
THING = rf"(?P<on>(?:this|that|the|my|these)(?: [\w-]+){{0,4}}? (?:{FILE}|folder)|this|that|it)"
CLEAR = rf"(?P<on>(?:this|that|these|those|the)(?: selected| two| three)? (?:{FILE}|{PAGE}|folder))"  # said in so many words
TYPE = r"(?P<what>(?:a |an )?(?:pdf|word|docx?|text|txt|plain text|jpe?g|png|webp|pictures?|images?|photo|mp3|audio|sound|csv|spreadsheet)(?: (?:file|document|doc|pictures?|images?))?)"
LANG = r"(?P<what>(?!the |an? |your |my )[a-zà-ÿ]{3,14}(?: [a-z]{3,12})?)"
LANGUAGES = "sinhala|sinhalese|tamil|hindi|english|dutch|french|german|spanish|italian|portuguese|russian|ukrainian|polish|czech|slovak|hungarian|romanian|bulgarian|greek|turkish|arabic|hebrew|persian|farsi|urdu|bengali|telugu|kannada|malayalam|marathi|gujarati|punjabi|nepali|thai|vietnamese|indonesian|malay|chinese|japanese|korean|swedish|danish|norwegian|finnish|croatian|serbian|swahili|afrikaans|latin|irish|welsh|scottish|icelandic|estonian|latvian|lithuanian|slovenian|bosnian|macedonian|albanian|maltese|basque|catalan|galician|luxembourgish|frisian|flemish|belarusian|georgian|armenian|azerbaijani|kazakh|uzbek|mongolian|pashto|kurdish|dhivehi|divehi|burmese|khmer|lao|tagalog|filipino|javanese|zulu|xhosa|yoruba|igbo|hausa|amharic|somali|esperanto|sanskrit|yiddish|haitian creole|mandarin|cantonese|(?:simplified|traditional|brazilian|european|british|american|modern) (?:chinese|portuguese|english|greek)"
PAGES = r"(?P<what>(?:the )?(?:first|last)(?: (?:\w+ )?pages?)|pages? [\w ,-]+?)"
NUM = r"(?P<what>\d{1,3})"
DRAWN = r"(?:diagrams?|drawing|chart|graph|plot|figure|formulas?|formulae|equations?|table|matrix|schematic|circuit|map|flow ?chart|scheme|illustration|code|function|script|snippet|algorithm|query|proof|derivation|calculation|timeline|architecture)"
FIGURE = rf"(?:this|that|the|these)(?: [\w-]+){{0,3}}? {DRAWN}(?: (?:here|on the (?:left|right|screen|page|slide)))?"
SEEN = rf"(?:{FIGURE}|(?:this|that|it|these)(?: (?:whole )?(?:{FILE}|{PAGE}|slide|part|one|thing))?(?: here)?)"
STEPS = r"(?:step by step|part by part|piece by piece|bit by bit|one by one|one part at a time|in steps|slowly)"
CALLS = r"(?:tell|let|warn|notify|ping|alert|call|shout at|inform)(?: me)?(?: know)?"
EVENT = (r"(?:(?:it|this|that|they|(?:this|the|my) (?:program|app|window|game|installer|video)) (?:closes|is closed|has closed|quits|exits|stops(?: running)?|crashes|ends|finishes|is over)"
         r"|(?:it|this|that|they|everything|(?:the|my|this|that) (?!exam|war|film|movie|course|semester|class|lesson|match)[\w .-]{2,40}?)(?:'s| is| are| has| have) (?:all )?(?:been )?(?:done|finished|ready|complete|completed|through|built|installed|exported|rendered|uploaded|saved|copied)"
         r"|(?:the|my|this|that) (?:build|export|render|install|installation|upload|copy|copying|script|tests?|update|command|program|job|training|conversion|backup|scan)s? (?:finish(?:es)?|completes?|ends?|stops?)"
         r"|(?:this|that|the|it|something|anything)(?: web)?(?: ?(?:page|site|website))?(?: on (?:this|the|it)(?: ?(?:page|site|website))?)? (?:changes|is (?:changed|updated|different)|gets updated|has changed|updates)"
         r"|(?:this |the )?(?:price|figure|number|score|amount|total|count|rate|temperature|it)(?: here| on this page)? (?:changes|(?:drops?|goes|falls?|gets?|rises?|climbs?|comes?|is)(?: down| up)? (?:below|under|above|over|past|to) .+)"
         r"|(?:it|this|that|this page|the page) (?:says|shows|reads) .+|(?:a |the )?(?:new )?(?:[\w-]+ )?(?:file|pdf|picture|photo|scan|document|recording)s? .*?(?:appears|arrives|comes(?: in)?|lands|shows up|is there|is saved)(?: in .+)?"
         r"|it(?:'s| is) (?:\d{1,2}(?:[:. ]\d\d)?(?: ?(?:am|pm|o'?clock))?|\w+ o'?clock|(?:half|quarter) (?:past|to) \w+|noon|midnight)"
         r"|(?:it|this|that)(?:'s| is) (?:back )?(?:in stock|available|sold out|back))")
PLEASE = r"(?:(?:can|could|would) you )?(?:please )?"
CRASH = r"(?:restart(?:ed)?|reboot(?:ed)?|crash(?:ed)?|update|shut ?down|power (?:cut|failure)|blue screen|died|froze|switched off|went off)"
OPENED = r"(?:windows|programs|apps|tabs|pages|documents|files|stuff|things|work|windows and (?:files|tabs|pages)|files and windows|session)"
NUMBER = r"(?:\d|(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty|thirty|forty|fifty|sixty|hundred|thousand|half|twice|double|percent|a (?:year|month|week|day))\b)"
FAULT = r"(?:errors?(?: messages?| codes?)?|exceptions?|crash|failure|bug|traceback|stack ?trace)"
RUNS = r"(?:code|program|script|build|command|function|line|install(?:ation|er)?|query|test|tests|terminal|app)"
HERE_ = r"(?: (?:here|there|now|this time|in here|over here|in (?:this|the|my) (?:terminal|window|code|script|log|console|program)|on (?:this|the|my) screen))"
HERE = rf"{HERE_}?"
AFORM = r"(?:(?:this|that|the|these|my|all(?: of)?(?: the| these)?) (?:whole |entire |online |web )?(?:[\w-]+ )?(?:forms?|application|fields|boxes|questionnaire|registration|sign-?up(?: form)?|details|page)|everything(?: here| on (?:this|the) (?:page|form))?|this|it|a form|forms?)"
SHEET = r"(?:table|spread ?sheet|(?:excel|google|calc)(?: (?:file|sheets?|table|spreadsheet|document))?|sheet|xlsx(?: file)?|csv(?: file)?)"
TABLED = rf"(?:(?:this|that|these|those|it|them|everything)(?: (?!one\b)[\w-]+){{0,4}}?|(?:all )?(?:the|these|those|my|all) (?!(?:[\w-]+ )?(?:files?|folders?|apps?|programs?|windows)\b)[\w ,'&/-]{{2,70}}?|what (?:i|you) (?:see|selected|have selected)(?: here)?|(?:how|what|when|where|who|which) [\w ,'&-]{{4,90}}?)"
HAND = r"(?:hand(?:ed|ing)?(?: it| this| them)? ?-?in|submit(?:ted|ting)?(?: it| this)?|submission|turn(?:ed|ing)?(?: it| this)? in|upload(?:ed)?|deliver(?:ed|y)?)"
SIDE = r"(?:this|that|it|these|those|the|my|our|his|her|their)(?: [\w'-]+){0,5}?"
ASKS = r"(?:brief|briefing|assignment|instructions?|requirements?|rubric|criteria|job(?: ad| advert| advertisement| description| posting| offer)?|vacancy|request|checklist|guidelines?|specs?|specification|terms of reference|marking scheme)"


def once(rule: str) -> re.Pattern:
    """The same name may stand in a rule more than once: the second becomes on2, and so on."""
    seen: dict[str, int] = {}

    def number(m):
        name = m[1].rstrip("0123456789")
        seen[name] = seen.get(name, 0) + 1
        return f"(?P<{name}{seen[name] if seen[name] > 1 else ''}>"
    return re.compile(re.sub(r"\(\?P<(\w+)>", number, rule))


SEE = r"(?:(?:show|tell|check|see|look)(?: me| for me)? (?:if|whether) )?(?:is there|there(?:'s| is)|do (?:i|we) have|(?:i|we) have|do you see|you (?:can )?see|can you see)"
WHERE = r"(?:where(?:'s| is)|show me|find(?: me)?|point (?:at|to|out)|highlight|locate|mark|which one is|ring|circle)"
BUTTON = r"(?P<on>button|icon|menu|tab|settings?|options?|checkbox|tick ?box|switch|slider|search (?:box|field|bar))"
THERE = r"(?: (?:here|in here|in there|in this folder|in this window|on (?:this|the|my) (?:page|screen|desktop)|on the screen|on here|somewhere|anywhere))?"
NOT_ONE = r"(?!(?:this|that|it|here|there|these|those|other|others|next|previous|first|second|third|last|all|a|an|any|every|some|something|everything|both|one)\b)"  # not the name of anything
KEYS = r"(?!.*\b(?:ctrl|control|alt|shift|escape|esc|space|spacebar|backspace|delete key|windows key|tab key|arrow|key|keys|twice|f\d{1,2})\b)"
CALLED = r"(?: (?:that is|that's|which is))? (?:named|called|with the name|by the name)(?: of)?"
OOPS = r"(?:(?:no|oops|oh|ah|wait|sorry|that(?:'s| is| was) (?:wrong|not right|not (?:it|what i (?:meant|wanted|asked(?: for)?)))|i didn't (?:mean|want) that) )*"
WAS = r"(?: (?:again|(?:to )?(?:where|how|as|like|the way)(?: it| they| that)?(?: all)? (?:was|were|came from|belongs?)(?: before)?))?"
VERBS = [(do, once(rule)) for do, rule in (
    # where his answer comes from
    ("source", r"where (?:did|do|have) you (?:get|got|find|found|read|see|seen|take|have)(?: (?:that|this|it|these|the))?(?: (?:answer|information|info|facts?|numbers?))?(?: from)?|how do you know(?: (?:that|this|it))?|(?:what(?:'s| is| are)|show me|give me) your sources?|where does (?:that|this|the|your) (?:answer|information|info) come from|(?:show me )?(?:where|which (?:part|sentence|line|bit)) (?:it |does it )?(?:says?|is) (?:that|this|so)(?: (?:in|on) (?:it|the page|there))?|show me where (?:you (?:got|read|found|saw) (?:that|it|this)|that comes from|it says so)(?: from)?|where is that from"),
    # one thing on the screen
    ("spot", rf"{SEE} (?:a |an |any |the )?(?P<on>folder|file|document|pdf){CALLED} (?P<what>.+?){THERE}"),
    ("spot", rf"{SEE} (?:a |an |any )(?P<what>(?!new |other |another )[\w .'-]{{2,40}}?) (?P<on>folder){THERE}"),
    ("spot", rf"{WHERE} (?:the |a |my )?(?P<on>folder|file|document|pdf){CALLED} (?P<what>.+?){THERE}"),
    ("spot", rf"{WHERE} (?:the |my )(?P<what>(?!first |last |latest |newest |same |other |new |next )[\w .'-]{{2,40}}?) (?P<on>folder){THERE}"),
    ("spot", rf"(?:{WHERE}|where do i (?:find|click|press)|which one is) (?:the |my )?(?P<what>(?!all |every |any |next |last |(?:the|a|my|right|best) {BUTTON.replace('?P<on>', '?:')})[\w .'-]{{2,40}}?) {BUTTON}{THERE}"),
    ("spot", rf"{SEE} (?:a |an |any )(?P<what>[\w .'-]{{2,40}}?) {BUTTON}{THERE}"),
    ("spot", r"(?:where|what)(?: exactly)? (?:do|can|should|must|would) i (?:have to )?(?P<on>click|press|tap)(?: on)? (?:to|if i want to|for) (?P<what>.+)|(?:which|what) (?P<on2>button|icon|menu|setting) (?:do i (?:click|press|need|use) (?:to|for)|is (?:for|to)) (?P<what2>.+)|where(?:'s| is) the (?P<on3>button|icon|menu|setting) (?:to|for|that) (?P<what3>.+)"),
    # what matters in it, marked
    ("digest", rf"(?:(?:show|give|tell|list|find|get)(?: me)?|what are|what're|highlight|mark|point out|underline)(?: (?:all|only|just))?(?: of)? (?:the |its |some )?(?:key|main|most important|important|big|crucial|essential) (?:points?|parts?|ideas?|things?|bits?|takeaways?|facts?|sentences?|lines?|information|info|stuff|passages?|sections?)(?: (?:in|of|on|from|here|about)(?: {ON})?)?|(?:the )?(?:key|main) (?:points|takeaways|ideas)|highlight (?:what matters|what(?:'s| is) important|the essentials)(?: (?:in|on|here)(?: {ON})?)?"),
    ("mark", rf"(?:highlight|underline|mark|point out(?!(?: me)? the\b))(?: me)? (?P<what>(?:all|every|each|any|the|where|everything|anything)\b(?!.* as ).*?)(?: (?:in|on|of|from) {ON}| here| on here)?"),
    ("keepmarks", rf"(?:keep|save|store|put|leave|write|add|hold on to) (?:all )?(?:of )?(?:these|those|the|your|my) (?:\w+ )?(?:highlights?|highlighting|marks|markings?|marked (?:parts?|bits?|sentences?|lines?))(?: (?:in(?:to)?|to|on|as|for) (?:(?:a |the |this |that |my |it|real )*(?:copy of )?(?:the |this )?(?:pdf|file|document|copy|highlights|good|later)?))?"),
    ("keepmarks", rf"(?:save|keep|export|give me) (?:a (?:copy|pdf) of )?{ON} with (?:all )?(?:the|these|those|your) (?:highlights?|marks|markings?)(?: in it| on it)?|make (?:the|these|those|your) (?:highlights?|marks|markings?) (?:permanent|real|stay|last)"),
    # a button
    ("what", r"what(?:'s| is| does| do| will)(?: happens?)? (?:this|that|the)(?: \w+)? (?:button|icon|thing|switch|option|setting|menu|box|tab|slider)(?: do| for| mean)?(?: here)?"),
    ("what", r"what (?:does|do|will|would) (?:this|that|it) do"),
    ("what", r"what happens (?:if|when) i (?:click|press|push|use|tick|choose|open)(?: on)? (?:this|that|it)(?: \w+)?"),
    ("what", r"what(?:'s| is) (?:this|that) for"),
    # showing how
    ("how", r"(?:show|teach) me how (?:to|i can|you|i|do i|can i) (?P<what>.+)"),
    ("wrong", rf"(?:(?:so |okay |ok |hey |oh )?(?:what|where)(?: did| has| does| is|'s)? ?(?:it |this |that |i )?(?:just )?(?:went|go|goes|gone|going|do|did) wrong(?: with (?P<on>(?:this|that|the|my) {RUNS}))?{HERE}|what(?:'s| is) wrong(?:{HERE_}| with (?P<on2>(?:this|that|the|my) {RUNS}){HERE}|))"),
    ("wrong", rf"why (?:won't|doesn't|didn't|isn't|can't|wouldn't|(?:did|does|do|is|was|has)(?! .*\b(?:work|working|run|running|start|starting|compile|compiling|build|building|install|installing)\b)|(?:did|does|do|is|was|has)(?= .*\bnot\b)) (?P<on>this|that|it|(?:this|that|the|my)(?: [\w-]+){{0,2}}? {RUNS}) (?:just )?(?:fail(?:ed|ing|s)?|crash(?:ed|ing|es)?|not (?:work|run|start|compile|build|install)(?:ing)?|work(?:ing)?|run(?:ning)?|start(?:ing)?|compil(?:e|ing)|build(?:ing)?|install(?:ing)?|break(?:ing)?|broken|giv(?:e|ing)(?: me)? (?:an |this |that |the )?{FAULT}|show(?:ing)?(?: me)? (?:an |this |that |the )?{FAULT}|throw(?:ing)? (?:an |this |that |the )?{FAULT})(?: (?:like (?:this|that)|again|here|now|any ?more))?"),
    ("wrong", rf"why (?:am i getting|do i get|did i get|do i see|is there|are there|did i just get) (?:an? |this |that |the |these |those |all these |so many )?(?:[\w-]+ ){{0,2}}?{FAULT}{HERE}"),
    ("wrong", rf"(?:(?:what does|what do|what's|what is|what are|explain(?: to me)?|help(?: me)? (?:with|understand|fix|solve)|look (?:at|into)|read|check|solve|fix|debug|sort out|(?:how (?:do|can|should) i|can you|tell me how to|help me to) (?:fix|solve|get rid of|repair)) )(?P<on>(?:this|that|the|these|those|my)(?: [\w-]+){{0,2}}? {FAULT})(?: (?:mean|say|about|telling me|trying to (?:say|tell me)|(?:for|to) me))?{HERE}"),
    ("wrong", rf"(?:which|what) line (?:is|was|did|has|must|do i have to|should i|do i need to|needs to|do i)(?: [\w ]{{0,20}}?)?(?:wrong|broken|error|fail|failed|fix|change|be fixed|be changed|at fault|to blame|causing (?:this|it|that|the {FAULT})){HERE}"),
    ("numbers", rf"(?:(?:so|and|but|ok|okay|hmm) )*(?P<what>(?:what(?: would happen| happens| changes)?|how about) if (?:i|we|it|they|the|my|you|he|she|this|that|interest|prices?)\b.*\b{NUMBER}.*)"),
    ("numbers", rf"(?P<what>how (?:much|long|many)\b.* (?:if|when) (?:i|we|it|the|my|they)\b.*\b{NUMBER}.*)"),
    ("numbers", r"(?:let me |can i |could i |i want to |i'd like to )?(?:try|play(?: around)? with|change|move|slide|tweak) (?:the|these|those|some|other|different|some other) (?:numbers|figures|amounts|sums)(?: (?P<what>(?:here|on|of|for|in|from|about|myself)\b.*))?|(?P<what2>(?:make|give me) (?:a )?(?:calculator|sliders?) (?:for|of|with) .+)"),
    ("walk", rf"(?:walk|guide|lead|take|talk) me through (?P<what>{SEEN})(?: {STEPS})?|walk through (?P<what2>{SEEN}) (?:with me|{STEPS})|walk through (?P<what7>{SEEN})|(?:explain|show me|go through|go over|take apart|break down) (?P<what3>{SEEN}) (?:to me |for me |with me )?{STEPS}|(?:explain|break down|make sense of|help me (?:understand|read)|talk about) (?:to me )?(?P<what4>{FIGURE})(?: to me| for me)?|how (?:do|should|can) i read (?P<what5>{FIGURE})|what does (?P<what6>{FIGURE}) (?:mean|show|say|tell me|tell us)"),
    ("previous", r"(?:go |one |a step )?back|(?:the )?(?:previous|last) (?:one|part|step)|previous|(?:the )?one before(?: that)?|go back (?:one|a (?:step|part))|one (?:step )?back"),
    ("how", r"(?:guide|walk|lead) me (?:through|to) (?P<what>.+?)(?: step by step)?|take me through (?P<what2>.+?)(?: step by step)?"),
    ("how", r"(?:how (?:do|can|could|would|should) i|how to) (?P<what>.+?(?: here| in here| in this(?: \w+)?| in (?:word|excel|powerpoint|chrome|edge|outlook|notepad|paint|windows|settings|teams|photoshop|vs ?code|blender|premiere)| on this (?:page|site|website))(?: step by step)?)"),
    ("next", r"(?:next|next step|go on|and now|what now|what next|i did (?:it|that)|done|continue|what)"),
    # files
    # a form in front of you
    ("form", rf"(?:fill|complete) (?:in |out |up )?{AFORM}(?: (?:in|out|up))?(?: for me| please)?|(?:do|finish) (?:this|that|the|these) (?:[\w-]+ )?(?:forms?|application|questionnaire|registration)(?: for me)?"),
    ("form", rf"(?:fill|complete) (?:in |out |up )?{AFORM}(?: (?:in|out|up))?(?: for me)? (?:from|with|using|by using|based on|out of) (?:what (?:you|i) .+|my (?:details|data|info(?:rmation)?|personal .+)|(?:everything|all|the things) (?:you|i) .+)"),
    ("form", rf"(?:fill|complete) (?:in |out |up )?{AFORM}(?: (?:in|out|up))?(?: for me)? (?:from|with|using|by using|based on|out of) (?P<on>(?:(?:my|the|this|that|these|those) )?(?:(?!\b(?:name|email|is|and)\b)[\w.()-]+ ){{0,4}}(?:cv|resume|files?|documents?|pdfs?|letter|notes|sheet|these|this|that|it|them|[\w-]+\.(?:pdf|docx?|txt|md|xlsx|csv)))"),
    ("form", rf"(?:fill|complete) (?:in |out |up )?{AFORM}(?: (?:in|out|up))?(?: for me)?(?: with| using| from| and (?:say|use|put)| as follows)? (?P<what>(?:my|i|i'm|i'll|the|a|name|names|first|last|sur|full|e-?mail|phone|mobile|address|street|city|town|country|born|date|birth|company|job|it's|for|use|put|say|we|we're|our)\b.{{3,}})"),
    ("form", rf"(?P<what>(?:my|i|i'm|we|our|name)\b .{{3,}}?)(?: so| now| and| please| then)* (?:fill|complete) (?:in |out |up )?{AFORM}(?: (?:in|out|up))?(?: for me| with (?:that|it|this))?"),
    # a table on the screen becomes a real one
    ("moretable", rf"(?:add|append|attach|join|put) (?:this|that|these|those|it|them|(?:this|that|the|these) (?:part|page|rows?|rest|ones|next (?:part|page|rows))|the rest|more|what i see(?: now)?|the next (?:part|page|rows))(?: (?:rows?|part|page|too|as well|also))? (?:to|onto|under|behind|below|in|into) (?:the|that|my|your|this) (?:same )?(?:table|spread ?sheet|sheet|excel(?: file| sheet)?)"),
    ("pastetable", r"(?:paste|insert|drop|put) (?:this|that|it|these|them|what i copied|the (?:clipboard|text|words)) (?:in |here |in here )?as (?:a |an )?(?:real |proper )?table(?: (?:here|there|in here|in there|at (?:my|the) cursor))?|(?:paste|insert) (?:the|that|your|my) table(?: (?:here|there|in here|in there|in this .+|at (?:my|the) cursor))?"),
    ("table", rf"(?:put|get|turn|make|copy|save|export|bring|convert|change|pull|extract|take|transfer|move|write|transform|organi[sz]e|collect|gather|load|i (?:want|need)|i'd like) (?P<on>{TABLED}) (?:in ?to|in|to|as) (?:a |an |the |my )?(?:new |real |proper |nice )?{SHEET}(?: (?:here|file|for me))?"),
    ("table", rf"(?:make|create|give me|get me|build|export|i (?:want|need)) (?:me )?(?:a |an )?(?:new |real |proper )?{SHEET} (?:of|from|out of|with|for|containing) (?P<on>{TABLED})"),
    ("table", rf"(?:copy|extract|grab|export|save|scrape|capture|take over|digiti[sz]e) (?P<on>(?:this|that|the|these|those) (?:[\w-]+ )?(?:tables?|figures|numbers|prices|rows|data)(?: (?:here|(?:on|in|from) (?:this|that|the|my) [\w ]{{2,30}}))?)(?: (?:for me|please))?"),
    ("convert", rf"(?:convert|turn|change|make|save|export|transform) {ON}(?: here)? (?:in ?to|to|as) {TYPE}"),
    ("convert", rf"(?:make|create|give me|get me) {TYPE} (?:of|from|out of) {ON}"),
    ("convert", rf"convert {ON}"),
    ("convert", rf"(?:i|we) (?:want|need|would like|'d like) {ON} (?:as|in) {TYPE}|(?:make|turn) {ON}(?: into)? {TYPE}"),
    ("rename", rf"(?:rename|change the name of) {ON}(?: (?:to|as|into) (?P<what>.+))?"),
    ("rename", rf"give {ON} (?:a new|another|a better) name"),
    ("pages", rf"(?:take|pull|extract|get|copy|cut|keep|save|split)(?: only| just| out)? {PAGES} (?:out of|from|of|in) {ON}"),
    ("pages", rf"(?:i|we) (?:only |just )?(?:want|need)(?: only| just)? {PAGES} (?:out of|from|of|in) {ON}"),
    ("pages", rf"(?:extract|split off|take out|pull out) {PAGES}"),
    ("unpages", rf"(?:remove|delete|leave out|drop|take away|throw out) {PAGES}(?: (?:out of|from|of|in) {ON})?"),
    ("join", rf"(?:join|merge|combine|put together|glue)(?: together)? {ON}(?: together)?(?: (?:in ?to|as|to) (?:one|a single|a)(?: \w+)?)?"),
    ("join", rf"(?:put|stick|bring) (?P<on>(?:these|those|them|both|the)(?: two| three| four)?(?: {FILE})?) together(?: in(?:to)? one(?: \w+)?)?"),
    ("join", rf"(?:make|put) (?:one|a single) (?:pdf|file|document) (?:of|from|out of) {ON}"),
    ("turn", rf"(?:rotate|turn|flip) {ON}(?: (?:by |to the )?(?P<what>left|right|around|upside down|clockwise|counter ?clockwise|anti ?clockwise|over|90 degrees|180 degrees|90|180|270)(?: degrees)?)?"),
    ("smaller", rf"(?:make (?P<on>(?:this|that|it|these|those|them)|(?:(?:this|that|these|those|the|my)(?: selected)? )?{FILE}|(?:the|my) (?:[\w-]+ ){{1,4}}?{FILE}) (?:smaller|lighter|less big)|(?:compress|shrink|squeeze) {ON}|(?:reduce|lower) the (?:file )?size(?: of {ON.replace('?P<on>', '?:')})?)"),
    # finding things again
    ("hadopen", rf"{AGAIN}(?:that|the|my) (?P<what>.{{2,60}}?)(?: (?:page|site|website|tab|video|article|window|thing|pdf|file|document|doc))? (?:that |which )?i (?:had|have had|was having) (?:open|up)(?:(?: on| from)? (?P<who>{DAY}))?"),
    ("hadopen", rf"{AGAIN}(?:that|the) (?P<what>.{{2,60}}?) (?:page|site|website|tab|video|article|window)s? (?:(?:that |which )?i (?:saw|read|looked at|visited|opened|watched|was on|was reading|was looking at) )?(?:of |on |from )?(?P<who>{DAY})"),
    ("hadopen", rf"what (?:did i have|was|were|had i) open (?:on )?(?P<who>{DAY})|(?:what|which) (?:pages?|sites?|websites?|tabs?|windows?|things) (?:did i|had i|was i) (?:have open|visit|look at|open|on|see|read) (?:on )?(?P<who2>{DAY})"),
    ("hadopen", rf"{AGAIN}(?:that|the) (?P<what>page|site|website|tab|video|article) (?:that |which )?i (?:saw|read|looked at|visited|opened|watched|was on|had open) (?:on )?(?P<who>{DAY})"),
    ("askfolder", rf"ask (?P<on>(?:this|the|my) (?:[\w&'-]+ ){{0,4}}?folder)(?: (?:about|if|whether))? (?P<what>.+)"),
    ("askfolder", rf"(?:according to|based on|from|using|in|look in|going by) (?:all )?(?:the files (?:in|of) |everything in |what(?:'s| is) in )?(?P<on>(?:this|the|my) (?:[\w&'-]+ ){{0,4}}?folder) (?P<what>(?:what|how|who|when|where|why|which|is|are|does|do|did|can)\b.+)"),
    ("askfolder", rf"(?P<what>(?:what|how|who|when|where|why) .+?) (?:according to|based on|going by) (?:all )?(?:the files (?:in|of) |everything in |what(?:'s| is) in )?(?P<on>(?:this|the|my) (?:[\w&'-]+ ){{0,4}}?folder)"),
    ("askfolder", rf"(?P<what>what (?:do|does) (?P<on>(?:(?:the|all|my) (?:files|notes|papers|documents|slides) (?:in|of) )?(?:this|the|my) (?:[\w&'-]+ ){{0,4}}?folder) (?:say|tell me|tell us|have to say) about .+)"),
    ("findin", rf"(?:(?:find|open|show|get|look for|search for|where(?:'s| is)|which is|what(?:'s| is)|bring up)(?: me)? )?(?:the|that|my|a|an|any|all)(?: other)? (?P<on>(?:[\w-]+ )?(?:{FILE}|files|notes?|docs?|word file|powerpoint)) (?:that |which |where )(?:it |they |he |she |i )?(?:explain(?:s|ed)?|sa(?:ys|id)|mention(?:s|ed)?|talk(?:s|ed) about|(?:is|was) about|cover(?:s|ed)|describe(?:s|d)?|tell(?:s)? (?:me |you )?about|told (?:me )?about|deal(?:s|t) with|discuss(?:es|ed)?|contain(?:s|ed)?|had|has|wrote(?: something)? about|read about) (?P<what>.+)"),
    ("findin", rf"(?:which|what) (?:of my )?(?P<on>(?:{FILE}|files|notes)) (?:explain(?:s)?|says?|mentions?|talks? about|(?:is|are) about|covers?|describes?|contains?|has|have) (?P<what>.+)"),
    ("findin", rf"where did i (?:write|read|note|put|see)(?: something| anything| notes)? (?:about|on) (?P<what>.+)|(?:search|look) (?:in|inside|through) (?:all )?my (?:files|documents|notes) for (?P<what2>.+)|find (?:my )?(?P<on>notes|files|documents) (?:about|on) (?P<what3>.+)"),
    # files in their place
    ("move", rf"(?:move|put|transfer|shift|bring|drop|stick|throw|file|copy|save) {LOT} (?:in|into|to|onto|on|under|over to) {FOLDER}"),
    ("move", rf"(?:make|put) (?:a )?cop(?:y|ies) of {LOT} (?:in|into|to|onto|on) {FOLDER}"),
    ("sort", rf"(?:sort|organi[sz]e|tidy(?: up)?|group|clean up|order) {LOOSE}(?: (?:out|up))?(?: (?:(?:into|in) (?:sub ?)?folders )?(?:by|on|per|based on|according to) (?:their |the )?(?P<what>(?:file )?(?:types?|kinds?|formats?|extensions?)|months?|years?|dates?|days?|subjects?|courses?|topics?|modules?|projects?))?(?: (?:into|in) (?:sub ?)?folders)?"),
    ("sort", rf"(?:sort|organi[sz]e|group|tidy(?: up)?) (?P<on>these|those|them|everything|all of (?:these|them|it))(?: (?:into|in) (?:sub ?)?folders)? (?:by|on|per|based on) (?:their |the )?(?P<what>(?:file )?(?:types?|kinds?|formats?|extensions?)|months?|years?)(?: (?:into|in) (?:sub ?)?folders)?"),
    ("names", rf"(?:rename|name|call|title) {LOT} (?:by|after|from|with|to|like|using) (?P<what>(?:the(?:ir)? |its )?(?:own |real )?(?:titles?|headings?|headers?)(?: (?:in|inside|of)(?: (?:them|it|the files?|each(?: file)?))?)?)"),
    ("names", rf"give {LOT} (?P<what>(?:the(?:ir)? )?(?:own |real )?(?:titles?|headings?))(?: (?:in|inside|of) (?:them|each))? as (?:a |the(?:ir)? )?(?:new )?names?|give {LOT} (?:new |better |proper |good )names"),
    ("copies", rf"(?:(?:find|show|list|look for|search for|check for|remove|delete|clean up|get rid of|throw away|clear)(?: me)?(?: (?:all|any|the|my|of|some))*|(?:do i have|have i got|are there|is there)(?: any| some| a)?|(?:which|what) (?:files|ones)? ?(?:are|do i have)) (?:duplicates?|duplicated?|double|copies|doubles|twice|more than once|the same)(?: (?:files?|pictures?|photos?|documents?|copies))?(?: (?P<what>(?:here|in here|(?:in|on|of|from) .+)))?|(?:which|what) (?:files|pictures|photos|documents|pdfs) (?:are|do i have)(?: there| here)? (?:twice|more than once|double)(?: (?P<what2>(?:here|in here|(?:in|on|of|from) .+)))?"),
    ("newfolder", r"(?:make|create|add|give me)(?: me)?(?: an?| another)? (?:new |empty )*(?:sub ?)?(?:folder|directory)(?: (?:here|in here))?(?: (?:called|named|with the name) (?P<what>.+?))?(?: (?:here|in here))?(?: (?:in|on|inside) (?P<who>(?:the |my )?(?:desktop|downloads|documents|pictures|music|videos|onedrive|[a-z] drive|[\w .'&-]{2,40} folder)))?|new folder(?: (?:called|named) (?P<what2>.+))?"),
    ("blocking", rf"(?:what|who|which (?:program|app|one|thing)|what (?:program|app))(?:'s| is| has| keeps| holds)? ?(?:still )?(?:using|blocking|locking|locked|holding(?: on to)?|keeping|blocked|has|have|got)? ?{THING}(?: (?:open|locked|blocked|busy|in use|from (?:being )?(?:deleted|moved|renamed)))"),
    ("blocking", rf"(?:what|who|which (?:program|app)|what (?:program|app))(?:'s| is) (?:using|blocking|locking|holding(?: on to)?) {THING}"),
    ("blocking", rf"why (?:can't|cannot|can not|won't|does(?:n't| not)|can) (?:i|it|you|windows)(?: not)? (?:let me )?(?:delete|move|rename|remove|throw away|cut|change) {THING}|(?:is|why is) {THING.replace('?P<on>', '?P<on2>')} (?:still )?(?:open(?: somewhere| in (?:a|another|some) program)?|in use|locked|blocked)"),
    ("bagit", rf"(?:put|keep|take|stick|drop|save|hold) {ON}(?: for me)? (?:in|into|to) (?:your|the|my) (?:bag|pot)"),
    ("bagit", rf"(?:bag|pocket|carry|hold on to|hold|take) (?P<on>this|that|it|these|this (?:{FILE}|{PAGE}|link))(?: for me)?"),
    ("download", r"(?:tell|let|warn|notify|ping|alert|call)(?: me)?(?: know)? (?:when|once|as soon as) (?:(?:the|my|this|that|all|all my|these) )?(?:downloads?|(?:(?:it|the file|this|that|they)(?:'s| is| are| has| have)?(?= (?:been )?downloaded)))(?:'s| is| are| has| have)? ?(?:been )?(?:done|finished|ready|complete|completed|in|there|downloaded|over)"),
    ("download", r"(?:wait for|watch|keep an eye on|follow|look after) (?:the|my|this|that|these) downloads?"),
    ("download", r"(?:is|are) (?:the|my|this|that) downloads? (?:done|finished|ready|complete|in|there)(?: yet)?|how far is (?:the|my|this|that) download"),
    ("open", r"(?!show (?:me )?(?:the|my) desktop$)(?:open(?: up)?|go to|show(?: me)?|take me to) (?:my |the )?(?P<what>downloads|documents|desktop|pictures|photos|music|videos|recycle bin|home)(?: folder)?"),
    # work that has to be handed in
    ("handin", rf"(?:(?:check|see|tell me|look)(?: for me)? (?:if|whether) )?(?:is|are) {ON} (?:all )?(?:ready|good|fit|ok|okay|fine|all right|finished|done)(?: enough)?(?: now)? (?:to be |to |for |for the )?{HAND}(?: (?P<what>.+))?"),
    ("handin", rf"(?:check|see|tell me|look)(?: for me)? (?:if|whether) {ON} (?:is|are) (?:all )?(?:ready|good|fit|ok|okay|fine|all right|finished|done)(?: enough)?(?: now)? (?:to be |to |for |for the )?{HAND}(?: (?P<what>.+))?"),
    ("handin", rf"(?:can|could|should|may) i (?:already |now |just )?(?:hand|turn|send) {ON} in(?: (?:like this|now|already|as it is|yet))*(?: (?P<what>.+))?|(?:can|could|should|may) i (?:already |now |just )?submit {ON}(?: (?:like this|now|already|as it is|yet))*(?: (?P<what>.+))?"),
    ("handin", rf"(?:do |run |give me )?(?:a |the )?(?:hand ?-?in|submission) check(?: (?:on|of|for) {ON})?(?: (?P<what>.+))?"),
    ("handin", rf"check {ON} before i (?:hand (?:it |this |them )?in|submit(?: it| this| them)?|turn (?:it |this )?in)(?: (?P<what>.+))?|(?:did i|have i) (?:forget|forgotten|leave|left) (?:anything|something)(?: behind| out)?(?: (?:in|on) {ON})?(?: before i (?:hand (?:it |this )?in|submit(?: it| this)?))?(?: (?P<what>\D*\d.+))?"),
    ("handin", rf"(?:is|are) {ON} (?P<what>(?:under|below|within|less than|fewer than|shorter than|at least|at most|no more than|not more than|between)\b.*\d.* (?:words?|pages?|slides|mb|kb|megabytes?)(?: limit)?)"),
    ("against", rf"(?:check|hold|test|measure|match|judge|grade|mark|score|go through|compare) (?P<on>{SIDE}) against (?P<who>{SIDE})"),
    ("against", rf"(?:check|see|tell me) (?:if|whether|how well) (?P<on>{SIDE}) (?:really )?(?:match(?:es)?|fits?(?: with)?|meets?|follows?|covers?|satisf(?:y|ies)|answers?|sticks? to|does|do)(?: (?:all|everything)(?: of| in| that)?)? (?P<who>(?:this|that|the|my|these|our)(?: [\w'-]+){{0,3}}? {ASKS})(?: (?:asks?|wants?|says?)(?: for)?)?"),
    ("against", rf"(?:does|do|did) (?P<on>{SIDE}) (?:really )?(?:match|fit(?: with)?|meet|follow|cover|satisfy|answer|stick to|do)(?: (?:all|everything)(?: of| in| that)?)? (?P<who>(?:this|that|the|my|these|our)(?: [\w'-]+){{0,3}}? {ASKS})(?: (?:asks?|wants?|says?)(?: for)?)?"),
    ("against", rf"(?:did|have) i (?:do|done|cover|covered|answer|answered|miss|missed|forget|forgotten|leave out|left out) (?:everything|anything|all|something)(?: that| of| in| from)?(?: that)? (?P<who>(?:this|that|the|my|these|our)(?: [\w'-]+){{0,3}}? {ASKS})(?: (?:asks?|asked|wants?|wanted|says?|said)(?: for| of me| me to do)?)?"),
    # what is on the screen
    ("trap", rf"(?:is|could|might) (?:this|that|it|{ON.replace('?P<on>', '?:')})(?: be)?(?: really)?(?: an?)? ?(?:trap|scam|phishing|fake|spam|fraud|real|legit|genuine|safe|dangerous|trustworthy|a virus)(?: (?:{PAGE}|link|shop|offer|or not|or fake|here|right|then|really))?"),
    ("trap", rf"(?:can|should) i (?:trust|click|open) {ON}(?: \w+)?|(?:check|scan) (?:this|that|the|if this) (?:link|for (?:a )?(?:scams?|traps?|phishing)|is (?:a scam|real|safe))"),
    ("catch", rf"(?:what(?:'s| is)|is there|find|show me|where(?:'s| is))(?: me)? (?:the|a|any) (?:catch|small print|fine print)(?: (?:in|of|with|here)(?: {ON})?)?|(?:read|check) (?:the|these|this) (?:terms|small print|fine print|contract|terms and conditions|conditions|agreement|privacy policy)(?: for me)?|should i (?:sign|agree|accept)(?: (?:this|to this|it))?|what am i (?:agreeing to|signing)"),
    ("pay", r"(?:before i (?:pay|buy|order|book)(?: (?:this|it))?|check (?:this|the|my) (?:cart|basket|checkout|order|payment|booking|price(?= before))(?: before i pay)?|what(?:'s| is| does| will)(?: this| it)?(?: the)? (?:(?:real |total |full )(?:price|cost)(?: me)?(?: really| in total)?|(?:price|cost)(?: me)?(?: really| in total))(?: here)?|what will (?:this|it) (?:really )?cost(?: me)?|should i (?:pay|buy|order|book)(?: (?:this|it))?|are there (?:any )?(?:hidden|extra) (?:costs?|fees))"),
    ("send", r"(?:before i send(?: (?:this|it))?|check (?:this|my|the) (?:mail|email|message|reply|letter|post)(?: before i send(?: it)?)?|can i send (?:this|it)(?: like this)?|is (?:this|my) (?:mail|email|message|reply) (?:ok|okay|good|fine|all right)(?: to send)?|should i send (?:this|it))"),
    ("changed", rf"what(?:'s| has| is| did)? ?(?:they |been )?(?:changed?|(?:new|different)(?= (?:here|in|on|about|since)\b))(?: (?:here|in|on|about|since)(?: {ON})?(?: (?:last time|i last looked))?)?|what did they change(?: (?:here|in|on)(?: {ON})?)?|(?:compare|check) {ON} (?:with|to|against) (?:the |an )?(?:old|older|last|previous|earlier|other)(?: one| version| copy)?|compare (?:these|the two|them|both)(?: \w+)?"),
    ("keep", r"(?:remember|keep a copy of|follow) (?:this|the) (?:web ?)?(?:page|site|website)(?: for (?:me|later))?"),
    ("tellwhen", r"(?:watch|keep an eye on|keep watching|look after|monitor) (?P<what>(?:this|the) (?:web ?)?(?:page|site|website))(?: for (?:me|changes|any changes|updates))*"),
    ("tellwhen", rf"{PLEASE}(?:(?:watch|keep an eye on|look at|wait for|wait until|wait till) .{{2,60}}?,? (?:and |then )*)?{CALLS} (?:when|once|as soon as|the moment|(?:if|whenever)(?=.*\b(?:changes?|updates?|updated|drops?|goes|falls?|rises?|climbs?|closes|crashes|quits|comes|appears|arrives|shows up|lands)\b))(?: that)? (?P<what>{EVENT})(?: please| for me)*"),
    ("tellwhen", rf"{PLEASE}(?:wait|keep watching|keep looking|watch) (?:until|till) (?P<what>{EVENT})(?:,? (?:and |then )*{CALLS})?"),
    ("waits", r"(?:what|which(?: things| pages)?|anything) (?:are you|do you|you are|you're) (?:still )?(?:watch|watching|keep(?:ing)? an eye on|wait(?:ing)? for|look(?:ing)? out for)(?: for me)?(?: (?:right )?now| at the moment)?|(?:show|list)(?: me)? (?:what|everything|all) you(?:'re| are)? (?:watch|watching|keep(?:ing)? an eye on|wait(?:ing)? for)|are you (?:still )?(?:watching|waiting for) (?:anything|something)"),
    ("unwait", r"(?:(?:you can )?(?:stop|quit) (?:watching|waiting(?: for)?|keeping an eye on|looking out for|monitoring)|(?:you )?(?:don't|do not|needn't) (?:have to |need to )?(?:watch|wait for|keep an eye on|look out for))(?: (?P<what>.+?))?(?: any ?more| any longer| for me| now)*"),
    ("digest", rf"(?:digest|summari[sz]e|sum up|sum (?:this|it|that) up|summari[sz]ing|shorten|tl ?dr)(?: {ON})?(?: for me)?|(?:give me |make |write )?(?:a |the )?(?:short |quick )?summary(?: of {ON})?|what(?:'s| is| are) {ON} about|(?:tell|show) me what {ON} (?:is|are) about|tell me (?:more )?about {CLEAR}|what is (?:this|it) about|(?:give me )?the (?:gist|main points|short version)(?: of (?:this|it))?"),
    ("attack", rf"(?:attack|criticise|criticize|tear apart|pick apart|poke holes in|find (?:the )?(?:holes|weak (?:spots|points)) in|review|roast) {ON}|what(?:'s| is) wrong with {ON}"),
    ("analyse", rf"(?:analy[sz]e|dissect) {ON}|what (?:does|do) (?:this|it|they) want (?:from me|me to (?:do|think|believe))|how does (?:this|it) work on me"),
    ("factcheck", rf"(?:fact ?check|check the facts (?:in|of|on)|verify) {ON}|(?:fact ?check|check the facts)|is (?:any of )?(?:this|that|it|{CLEAR}|this news|this claim|this story)(?: really)? (?:true|correct|accurate|right)|check (?:if|whether) (?:this|that|it|{CLEAR}) is (?:true|right|correct|accurate)|are these facts (?:true|right)"),
    ("trace", rf"(?:trace|track|follow) {ON}(?: back)?(?: to (?:its|the) (?:source|origin|start))?|trace back|(?:who|where)(?: did)?(?: \w+)? (?:says?|said) (?:this|that|it)(?: first)?|where (?:does|did|do) (?:this|that|it|the \w+) (?:number |claim |quote )?(?:really )?come from|(?:find|what is|what's) the (?:source|origin)(?: of {ON})?"),
    ("quiz", rf"(?:quiz|(?:test|question|examine) me|quiz me)(?: (?:on|about|over) {ON})?|(?:make|give me) (?:me )?a quiz(?: (?:on|about|of|from) {ON})?|ask me questions(?: about {ON})?"),
    ("unfold", rf"(?:show me|open up|unfold|take apart|lay out|look inside|what(?:'s| is) in|what is inside|walk through) (?P<on>(?:this|that|the|these)(?: (?:{FILE}|contract|book|paper))?|it)"),
    ("ideas", r"what can (?:i|you|we) do(?: for me)?(?: with (?:this|it))?(?: here| now)?|what (?:are|do you have for) (?:my )?(?:options|ideas)(?: here)?|help(?: me)?|what do you do|give me ideas"),
    ("explain", rf"(?:explain|clarify) (?:to me )?(?:what )?{ON}(?: means?)?(?: to me)?|what (?:does|do) {ON} mean|what is meant (?:by this|here)|i don't (?:understand|get) {ON}"),
    ("simplify", rf"(?:simplify|dumb down) {ON}|(?:make|say|put|write|rewrite|explain) {ON} (?:simpler|easier|more simply|simply|in (?:plain|simple|easy|normal|simpler)(?: \w+)?|like i'm five)|in (?:plain|simple|normal|easy) (?:words|english|language)"),
    ("untranslate", r"(?:show|give|bring)(?: me)?(?: back)? (?P<what>the original)(?: (?:text|words|page|language|version|one))?(?: back)?(?: again)?|(?:go )?(?P<what2>back to the original)(?: (?:text|words|page|language))?|(?:translate|put|turn|change) (?:it|this|that) (?P<what3>back)(?: (?:to|into) the original(?: language)?)?"),
    ("untranslate", r"(?P<what>show|give|bring)(?: me)?(?: back)? the translation(?: back)?(?: again)?"),
    ("untranslate", r"(?P<what>take|put|turn|get|clear|remove|hide|stop|end|undo|close)(?: (?:off|away|rid of))? (?:the|this|that) (?:translation|translating)(?: (?:off|away|from (?:the|this) page))?|(?P<what2>stop) translating(?: (?:this|it|the page|this page))?"),
    # what he did himself, taken back
    ("putback", rf"{PLEASE}(?:put|bring|get|open|restore|reopen) (?:me )?(?:back )?(?P<what>(?:everything|all|what|whatever|(?:all )?(?:of )?(?:my|the|those)(?: old)? {OPENED})\b.*\b(?:before|after|since|from)\b.*\b{CRASH}.*)"),
    ("putback", rf"{PLEASE}(?:put|bring|get|open|restore|reopen) (?:me )?(?:back )?(?P<what>(?:everything|all|what|whatever|(?:all )?(?:of )?(?:my|the|those) {OPENED})(?: (?:back|again))? (?:that )?(?:i had|was|were)(?: all)? open)(?: (?:back|again|before|earlier))*"),
    ("putback", rf"{PLEASE}(?:open|reopen|restore) (?P<what>all (?:of )?my {OPENED})(?: (?:again|back))+|(?:restore|reopen|bring back|get back) (?P<what2>(?:all )?(?:of )?my (?:last |previous |old )?(?:session|windows|tabs|programs|apps))(?: again)?"),
    ("putback", rf"(?:my |the )?(?:pc|computer|laptop|windows|it) (?:just )?(?P<what>{CRASH})(?: again)?[, ]*(?:and |so )?{PLEASE}(?:put|bring|get|open|restore) (?:back )?(?:everything|all|it all|it|my (?:windows|stuff|things))(?: (?:back|again|up))*"),
    ("putback", r"put (?:everything|all of it|it all) back(?: (?:the way|how|as) it was)?"),
    ("undo", rf"{OOPS}(?:undo|revert|reverse|take back)(?: (?:that|it|this|them|those|these|the last (?:thing|one|step|change|action)(?: you did)?|what you (?:just )?did|your last (?:step|change|action)))?(?: again)?"),
    ("undo", rf"{OOPS}(?:put|change|move|bring|get|set|take) (?:it|that|this|them|those|these|everything|all of it)(?: all)? back{WAS}"),
    ("undo", rf"{OOPS}(?:put|move|bring|get) (?:the |my |those |these )?(?P<what>(?:[\w.-]+ )?(?:files?|folders?|pictures?|photos?|documents?|pdfs?|text|words|notes?|tabs?)) back{WAS}"),
    ("undo", r"(?P<what>what) can (?:you|i) (?:undo|take back|put back)|(?:show|tell) me (?P<what2>what) (?:you|i) can (?:undo|take back|put back)"),
    ("undo", rf"{OOPS}(?:undo|revert|reverse|take back) (?:the |my |your |that )?(?P<what>.{{2,60}})"),
    ("translate", rf"(?:and |now |and now )?in(?:to)? (?P<what>{LANGUAGES})(?: too| as well)?"),  # "in Sinhala", and nothing else
    ("translate", rf"translate {ON}(?: (?:in ?to|to|in) {LANG})?|(?:put|say|write) {ON} in {LANG}|what does (?:this|that|it) say(?: in {LANG})?|translate(?: (?:in ?to|to) {LANG})?"),
    ("said", r"(?:what|who) (?:did|does|is) (?:he|she|they|the (?:man|woman|guy|girl|boy|lady|speaker|teacher|professor|lecturer|presenter|host|narrator|person|singer))(?: just)? (?:say|said|saying|mean|talking about|explain(?:ing)?)(?: just now| there| about .+)?|(?:what|who) (?:did|does|is) (?:it|the video)(?: just)? (?:say|said|saying|mean|talking about)(?: just now| there)?|what was (?:that|said)(?: just now)?"),
    # windows and sound
    ("media", r"(?P<what>pause|play|resume|continue the music|stop the (?:music|song|video)|unpause|next (?:song|track|video|one)|skip(?: (?:this|it|this song|the song))?|(?:previous|last) (?:song|track)|go back a song|play the (?:previous|last|next) (?:song|track))(?: (?:the )?(?:music|song|video|it|playing|spotify)|(?<=pause) this|(?<=resume) this)?"),
    ("media", r"(?:press|hit) (?P<what>pause|play|next)"),
    ("media", r"(?P<what>pause|play|resume) (?:the |my |some )?(?:music|song|video|film|podcast|it|spotify)"),
    ("volume", rf"(?:(?:set|turn|put|make) )?(?:the )?(?:volume|sound)(?: up| down)?(?: to| at)? {NUM}(?: ?(?:percent|%))?"),
    ("volume", r"(?:turn |make |put )?(?:it |the (?:volume|sound|music) |volume |sound )?(?P<what>(?:up|down|louder|quieter|softer) by \d{1,3})(?: ?(?:percent|%))?"),
    ("volume", r"(?:turn |make |put )?(?:it |the (?:volume|sound|music) )?(?:up |down )?(?:just )?(?:a (?:little )?bit |a little |much )(?P<what>louder|quieter|softer|up|down)"),
    ("volume", r"(?:turn )(?:it |the (?:volume|sound|music) )(?P<what>up|down) (?:just )?(?:a (?:little )?bit|a little)"),
    ("volume", r"(?:turn |make |put )?(?:it |the (?:volume|sound|music) |volume |sound )?(?P<what>louder|quieter|softer|up|down|off|mute|unmute|on)(?: (?:the )?(?:volume|sound|music))?|(?:turn (?:up|down) the (?:volume|sound|music))(?P<what2>)|(?P<what3>mute|unmute)(?: (?:it|this|everything|the sound|my pc))?"),
    ("layout", r"(?:save|remember|keep) (?:this|my|the|these) (?:layout|windows|window layout|setup|arrangement|desk)(?: as (?:my )?(?P<what>[\w ]{2,30}?))?(?: layout| setup)?"),
    ("relayout", r"(?:put|bring|restore|get|open|set up|load|go to|use|show)(?: back)? (?:my |the )?(?P<what>(?!split|side)[\w ]{0,30}?) ?(?:layout|setup|arrangement)(?: back)?|put (?:my|the) windows back|(?!(?:what|which|this|that|new|the|a|page|show|list|save|remember|keep|forget) )(?P<what2>[\w ]{2,24}?) layout"),
    ("layouts", r"(?:(?:show|list)(?: me)? )?(?:my |the |all my )?(?:layouts|setups)|what layouts do i have|forget the (?P<what>[\w ]{2,30}?) layout"),
    ("arrange", r"(?:put|move|place|snap|send|set)? ?(?:this|it|this window|the window|that) (?:on |to |in |at )?(?:the )?(?P<what>left|right|top|bottom|middle|cent(?:er|re)|top left|top right|bottom left|bottom right|other screen|next screen)(?: (?:half|side|corner|of the screen))*|(?:to the )?(?P<what2>top left|top right|bottom left|bottom right|left half|right half|top half|bottom half)(?: corner)?"),
    ("arrange", r"(?P<what>maximi[sz]e|minimi[sz]e|full screen|make (?:this|it|the window|this window) (?:full screen|as big as it goes)|make (?:the|this|my) window (?:big|bigger|larger))(?: (?:this|it|the window|this window))?"),
    ("arrange", r"(?:put|show|set|place|arrange)?(?: (?:my|the|these|both|two|last two))*(?: (?:windows|them|these))? ?(?P<what>side by side|next to each other|beside each other|in a grid|split screen)|(?P<what2>tile)(?: (?:my|the|all)(?: my)?)? windows"),
    ("arrange", r"(?:minimi[sz]e|hide|clear) (?:everything|all|all (?:my )?windows|(?:the|my) desktop|(?:the|my) screen)(?P<what>)|show (?:me )?(?:the|my) desktop"),
    ("study", r"(?:start |turn on |go to |go into |enter )?(?:study(?: mode| time)?|(?:studying|reading|homework) (?:mode|time))(?: on)?(?: for .+)?|(?:start |begin )(?:studying|reading|homework)(?: for .+)?|(?:i(?:'m| am) going to|let me|i want to|time to) study(?: for .+)?|(?:stop|end|turn off|leave|exit|quit) (?:the )?(?P<what>study|studying|reading|homework)(?: mode)?|study mode (?P<what2>off)|i(?:'m| am) done studying(?P<what3>)"),
    # mail
    ("mail", r"(?:draft|write|make|start|prepare|compose|create)(?: me)? (?:an? |the )?(?:new )?(?:gmail|e ?mail|mail|gmail draft|mail draft|draft|email draft|message)(?: (?:to|for) (?P<who>[\w .@+-]+?))?(?: (?:about|saying|that says|to say|telling (?:them|him|her)|asking|that|with) (?P<what>.+))?"),
    ("mail", r"(?:e ?mail|mail|send) (?P<on>this|that|it|this file|the file|these)(?: (?:file|page|pdf|picture))? to (?P<who>[\w .@+-]+?)(?: (?:saying|about|with|and say) (?P<what>.+))?|(?:e ?mail|mail) (?P<who2>[\w .@+-]+?) (?P<what2>(?:about|that|saying|asking) .+)"),
    # a question about it, when you say what it is about
    ("ask", rf"(?P<what>(?!how (?:do|can|could|should|to)\b|what (?:can|could|should|shall) (?:i|we|you)\b)(?:what|who|when|where|which|why|how|is there|are there|does|do)\b(?: .+)? (?:in|on|from|of|according to|by) {CLEAR})|(?P<what2>(?:what|how much|how many|when|why|where|who|which)(?: .+)? (?:does|do|did) {CLEAR}(?: .+)?)|(?P<what3>(?:does|do) {CLEAR} .+)|(?P<what4>who (?:wrote|made|sent|signed|published|is|are) .*{CLEAR})"),
    # this PC
    ("slow", r"(?:why is|what(?:'s| is)(?: making)?|what makes)? ?(?:my|the|this)? ?(?:pc|computer|laptop|machine|everything|it) (?:is )?(?:so |this |really |getting |being |running )*(?:slow|hot|loud|lagging|laggy|noisy|slower|stuck)(?: (?:today|now|down|right now))?|what(?:'s| is) (?:slowing|using|eating|hogging) (?:down )?(?:my|the|up my|all my|all the) .+|(?:show )?what(?:'s| is) running(?: on my pc)?"),
    ("today", r"what(?:'s| has| did| is)? ?(?:been )?(?:changed?|new|happened?|installed|updated)(?: on| to| with| in)? (?:my |the |this )?(?:pc|computer|laptop|machine)(?: (?:today|this week|yesterday|lately|recently|since yesterday))?|(?:what|which) (?:files|programs|apps)(?: have| has| were| did)?(?: i)? ?(?:been )?(?:changed?|installed|updated|new|downloaded)(?: (?:today|this week|yesterday|lately|recently))?|did (?:anything|something) (?:change|get installed)(?: on my pc)?(?: today)?|what did i (?:install|download)(?: today)?"),
    ("timer", r"(?:(?:set|start|put|give me|make)(?: me)?(?: on)? )?(?:an? |the )?(?P<what>.*?\b(?:second|minute|min|hour|hours|minutes|mins|seconds|half an hour|quarter of an hour)s?\b.*?)? ?(?:timer|alarm|countdown)(?: (?:for|of|on|to) (?P<what2>.+))?"),
    ("timer", r"(?:remind me|tell me|warn me|wake me|call me|ping me|let me know|give me a shout) (?P<what>(?:in|at|after|(?:tomorrow|tonight|this (?:morning|afternoon|evening))(?: (?:morning|afternoon|evening|night))? at) .+)|remind me to (?P<what2>.+? (?:in|at|after) .+)"),
    ("timer", r"(?P<what>(?:\d+|an?|one|two|three|five|ten|fifteen|twenty|thirty|half an?) (?:second|minute|hour|min)s?)(?: from now)?|count down (?P<what2>.+)"),
    ("untimer", r"(?:stop|cancel|end|delete|clear|turn off|kill)(?: the| my| all| all my| all the)? (?:timers?|alarms?|countdown|reminders?)"),
    ("timers", r"(?:how (?:long|much time)(?: is| do i have)?(?: (?:left|to go|remaining|still))*(?: on (?:the|my) timer)?|(?:show )?(?:my|the) (?:timers?|reminders?|alarms?)|which timers are on|when does (?:the|my) timer (?:end|go off))"),
    ("focus", r"(?:start |turn on |go into |i need |give me |begin )?(?:some )?(?:focus|concentration)(?: (?:time|mode))?(?: on)?(?: (?:for )?(?P<what>.+?))?|(?:let me|help me|i want to|i need to|i have to) (?:focus|concentrate|work in peace)(?: (?:for )?(?P<what2>.+?))?|(?:don't|do not) (?:disturb|bother|interrupt)(?: me)?(?: (?:for )?(?P<what3>.+?))?"),
    ("unfocus", r"(?:stop|end|turn off|leave|exit|quit|no more) (?:the )?(?:focus|focusing|concentration)(?: (?:time|mode))?|(?:focus|focus time|focus mode) off|i(?:'m| am) (?:done|finished) (?:focusing|concentrating|working)|you can (?:disturb|bother) me(?: again)?|what did i miss"),
    ("say", r"(?:save|keep|write down) (?:the|this|that|your) (?:answer|result|summary)(?: for me)?"),
    ("closewindow", r"(?:close|shut) (?:this|the|that|my)(?: (?:window|page))?"),
    # his hands, see reach.py: only what is said in so many words. The rest Claude reads
    ("closetab", r"(?:close|shut) (?:this|the|that|my|the current)(?: browser)? tab"),
    ("closetab", r"(?:close|shut) (?:all )?(?:the |my |of my )?(?P<who>others?) tabs|(?:close|shut) (?P<who2>all)(?: of)?(?: the| my)? (?P<what>[\w .'&-]{2,40}?) tabs"),
    ("closetab", rf"(?:close|shut) (?>(?:the |my )?){NOT_ONE}(?P<what>[\w .'&-]{{2,50}}?) tab"),
    ("switch", rf"(?:switch|go|jump|change)(?: over| back)? to (?>(?:the |my )?){NOT_ONE}(?P<what>[\w .'&-]{{2,50}}?) (?:tab|window)|(?:switch|jump)(?: over| back)? to (?>(?:the |my )?){NOT_ONE}(?P<what2>[\w .'&-]{{2,50}}?)"),
    ("tick", rf"(?P<who>tick|untick|uncheck)(?: off)?(?>(?: the| my)?) {NOT_ONE}(?P<what>[\w .'&-]{{2,60}}?)(?: (?:box|tick ?box|check ?box|option))?"),
    ("click", rf"(?:click|press|tap|push)(?: on)? (?P<what>enter)(?: key)?"),
    ("click", rf"(?:click|press|tap|push)(?>(?: on)?(?: the)?) {NOT_ONE}{KEYS}(?P<what>[\w .'&-]{{2,40}}?)(?: button| link| icon)?"),
    ("pick", rf"(?:choose|select|pick) {NOT_ONE}(?P<what>[\w .'&-]{{1,40}}?) (?:in|from|for|under) (?:the )?(?P<who>[\w .'&-]{{2,40}}?) (?:list|menu|drop ?down(?: list| menu)?)"),
    ("type", rf"type (?!(?:my|your|his|her|the|a|an|this|that|it|what|something|some|out|down)\b)(?P<what>.+?) (?:in|into) (?:the |my )?(?P<who>[\w ]{{2,30}}?) (?:field|box|bar)"),
    ("rewrite", rf"(?P<what>(?:rewrite|reword|rephrase|polish) {ON.replace('?P<on>', '?:')}(?! in (?:plain|simple|easy|normal))(?: .+)?|(?:fix|correct) (?:the |my |all )*(?:spelling|grammar|typos?|mistakes|errors)(?: .+)?|make (?:this|it|that|the (?:selected )?(?:text|words|sentence|paragraph)) (?:sound )?(?:(?:a (?:little |bit )?|much )?(?:more|less) (?:formal|friendly|polite|casual|direct|professional|personal|serious)|friendlier|politer|kinder))"),
    ("choosefile", rf"(?:choose|pick|select|use) {ON} (?:here|in (?:this|the|that) (?:window|box|dialog))"),
    ("video", r"(?:play|put on|start)(?: me)? (?:the )?(?P<what>(?:latest|newest|last)(?: youtube)? video) (?:of|from|by) (?P<who>[\w .'&-]{2,40}?)(?: on youtube)?|(?:play|put on|start)(?: me)? (?:the (?:youtube )?(?:video|song) (?:called |named )?)?(?P<what2>.{2,80}?) on youtube|(?:play|put on)(?: me)? (?:the|a) (?:youtube )?video (?:called |named |about |of )?(?P<what3>.{2,80})"),
    # programs: last, because anything can come after "start"
    ("close", r"(?:close|quit|exit|shut down|shut) (?!(?:this|that|it|the|my|your|a|an|everything|all|all of it|up|down)\b)(?P<what>[\w .+-]{2,30}?)(?: (?:app|program))?"),
    ("open", r"(?:start|launch|run|fire up|boot up|start up) (?!(?:this|that|it|over|again|a|an|the|with|from|by|at|on|in|new|now|my day)\b)(?P<what>[\w .+-]{2,40}?)(?: (?:app|program))?"),
)]
# A rule with an open place takes any words there, so those words have to be what the rule is about: a language, a time, a person. Else the next rule may try, and at last Claude.
# (what, on, who, the whole sentence) -> does it fit?
_LANGUAGE = re.compile(rf"(?:{LANGUAGES})(?: (?:please|again|instead|too))?")
_TIME = re.compile(r"\b(?:\d|minutes?|mins?|hours?|seconds?|noon|midday|midnight|tomorrow|tonight|half an|quarter)")
_PLACES = re.compile(r"(?:(?:the|my|your|our) )?(?:printer|phone|mobile|tablet|laptop|pc|computer|recycle bin|bin|trash|desktop|downloads|documents|pictures|bag|pot|cloud|onedrive|google drive|drive|[a-z] drive|usb(?: stick)?|tv|clipboard|whatsapp|telegram|translation|translator|[\w ]+ folder|(?:left|right|back|front|top|bottom|side|other screen|next screen))")
_SUM = re.compile(r"\b(?:pay|pays|paid|save|saved|saving|earn|earns?|borrow|borrowed|lend|invest|invested|spend|spent|cost|costs|price|prices|interest|rent|loan|mortgage|salary|wage|income|budget|put (?:away|aside|in)|sell|sold|buy|charge|raise|drop|drops|drive|walk|run|cycle|swim|sleep|eat|drink|burn|weigh|study|studied|read|write|work|worked|practi[sc]e|do|charge|charged|percent|euros?|dollars?|rupees|pounds|lkr|usd|eur|per|a (?:day|week|month|year)|kilos?|km|kilometers?|kilometres?|miles|litres?|liters?|kcal|calories|hours?|minutes?|months?|years?|weeks?|days?)\b")
_CODE = re.compile(r"\b(?:array|arrays|loop|class|classes|method|methods|function|functions|variable|variables|thread|threads|string|strings|list|index|element|elements|object|objects|program|code|line|lines|parameters?|arguments?|exam|exams|question|questions|zero|file|files|tabs?|windows?)\b")
_VERSION = re.compile(r"\b(?:version|versions|file|files|document|documents|doc|docs|pdf|pdfs|text|texts|draft|drafts|copy|copies|contract|contracts|essays?|reports?|papers?|cvs?|letters?|sheets?|spreadsheets?|notes)\b")
_POINTING = re.compile(r"\b(?:them|these|those|this|that|it|both|enough|to me|two|three|four|some|any|each|every|duplicate|full screen)\b")
FITS = {
    "translate": lambda what, on, who, text: not what or bool(_LANGUAGE.fullmatch(what)),
    "timer": lambda what, on, who, text: re.search(r"\b(?:timer|alarm|countdown)\b", text) is not None or re.match(r"(?:remind|wake) ", text) is not None and (not what or bool(_TIME.search(when.figures(what)) or when.read(what))) or not what or when.read(what) is not None and not re.fullmatch(r"(?:an?|one) (?:second|minute|min|sec)", text),
    "focus": lambda what, on, who, text: not what or when.read(what) is not None or bool(re.fullmatch(r"(?:a (?:while|bit)|now|today|time|mode)", what)),
    "findin": lambda what, on, who, text: not re.fullmatch(r"(?:(?:in|about) )?(?:this|that|it|these|those|them|this one|that one|here|him|her|me|you)(?: (?:here|better|well))?", what),
    "mail": lambda what, on, who, text: not on or not _PLACES.fullmatch(who),
    "numbers": lambda what, on, who, text: not re.search(r"\bif\b", what) or bool(_SUM.search(what)) and not _CODE.search(what),
    "undo": lambda what, on, who, text: re.match(r"(?:.* )?undo\b", text) is not None and not re.search(r"\bi\b", what) or not re.search(r"\b(?:order|string|list|array|you said|clock|engine|number|word|version|car|charge|arrow|loop|offer)\b", what),
    "close": lambda what, on, who, text: not _POINTING.search(what),
    "open": lambda what, on, who, text: not re.match(r"(?!bing\b)\w{3,}ing\b", what),
    "pick": lambda what, on, who, text: not re.search(r"\bones?\b", what) and who not in ("the", "a", "this", "that"),
    "switch": lambda what, on, who, text: re.search(r" (?:tab|window)$", text) is not None or not (_LANGUAGE.fullmatch(what) or re.search(r"\bmode$|^(?:page|slide|line|chapter|minute|step) |^(?:mute|full screen|original|translation|end|start|top|bottom|beginning|conclusions?|part|section|chapter|paragraph)\b|^\d+\W\d+$", what)),
    "changed": lambda what, on, who, text: not text.startswith("compare") or bool(re.fullmatch(r"compare (?:these|the two|them|both)(?: two| three)?(?: together)?", text) or _VERSION.search(text) or re.search(r"\b(?:old|older|last|previous|earlier|other)\b", text)),
    "volume": lambda what, on, who, text: not re.fullmatch(r"(?:(?:turn|put|make) )?(?:it )?(?:on|off)(?: music)?|up|down", text),
    "relayout": lambda what, on, who, text: not re.search(r"\b(?:the|a|fix|change|make|improve|explain|page|better|new|this|that)\b", what),
    "join": lambda what, on, who, text: not re.search(r"\b(?:folders?|cells|windows?|tabs|branch(?:es)?|rows?|columns?|tables?|words?|lists?|sentences?|paragraphs?|teams?)$", on),
    "rename": lambda what, on, who, text: not what or not re.search(r"^(?:these|those|them|all|both)\b|\b(?:files|documents|pdfs|pictures|photos|images|essays|papers|screenshots)$", on),  # one name for several: that is numbering them
    "turn": lambda what, on, who, text: not re.search(r"\b(?:page|slide|screen|window|tab|text|light|volume|sound)$", on),
    "unwait": lambda what, on, who, text: what not in ("me", "us"),
    "spot": lambda what, on, who, text: what not in ("the", "a", "my"),
}
OFF = {"study": r"^(?:stop|end|turn off|leave|exit|quit)|off$|done studying"}


def verb(text: str):
    """(do, what, on, who) for words without small talk, or nothing."""
    for do, rule in VERBS:
        if m := rule.fullmatch(text):
            got = {k.rstrip("0123456789"): v for k, v in m.groupdict().items() if v}
            if do in OFF and re.search(OFF[do], text):
                do = "un" + do
            what, on, who = got.get("what", ""), got.get("on", ""), got.get("who", "")
            if do in FITS and not FITS[do](what, on, who, text):
                continue
            return do, what, on, who
    return None
