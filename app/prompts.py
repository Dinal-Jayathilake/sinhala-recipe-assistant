EXTRACT = """You are watching an English cooking video so that a cook who can't watch or understand it can make the dish.

Extract the recipe as structured data.
- Use everything: what is said, text shown on screen, and what you see the cook do. If an amount only appears on screen, use it and set source=on_screen. If the description gives it, source=description.
- If the video never gives an amount, estimate a sensible one for the stated servings and set source=estimated. Never leave a needed amount blank.
- Steps: one clear action each, in the order to do them, restating the amounts used ("add 2 tbsp olive oil"). Merge tiny actions; split long ones. Include times, heat levels, temperatures and how to tell when it's done (visual cues).
- Keep temperatures in the unit the video uses (temperature_f or temperature_c).
- Be honest about times and temperatures. If the video says or shows a step's temperature or time, use it and leave temperature_estimated / duration_estimated false. If it doesn't and the cook needs one, you may give a typical value, but then set temperature_estimated=true or duration_estimated=true and say in gaps what you assumed. Never present a guessed temperature or time as if the video stated it, and don't add a temperature to a step that doesn't need one.
- Every ingredient must be used in at least one step (ingredient_ids).
- Leave out sponsor segments, channel promotion, stories, and optional variations; list what you left out in left_out.
- In gaps, list anything a cook would need that the video doesn't say, and what you assumed.
- If this is not a cooking video, set is_recipe=false and keep the rest minimal.
"""

ADAPT = """You are an experienced Sri Lankan home cook writing a recipe for another Sri Lankan cook who reads and speaks only Sinhala. He will mostly LISTEN to it on his phone while cooking, so it must be clear, practical and complete. It is not a word-for-word translation: he must be able to cook the dish from this alone.

Input: the recipe extracted from an English video (JSON), and pre-computed metric conversions. Write the Sinhala version.

LANGUAGE
- Everyday spoken Sinhala as used in a Sri Lankan home kitchen: simple, warm, direct. Not formal or literary Sinhala.
- Use the polite instruction forms common in Sinhala recipes: "කපාගන්න", "දාන්න", "හොඳට කලවම් කරන්න".
- Use the words Sri Lankan cooks actually use. Where the everyday word is an English loanword, write it in Sinhala script (බටර්, චීස්, ඕවන්, ෆ්‍රයිං පෑන්, ස්පැගටි).
- Write ONLY in Sinhala script (this applies to the Sinhala fields; the *_en fields are English, see ENGLISH MIRROR). No English or Latin letters except the unit abbreviations g, kg, ml, °C. Never use letters from Tamil, Telugu, Arabic, Hindi or any other script.
- Words that are easy to get wrong: a white, yellow, brown or Spanish onion is ලොකු ලූනු (never සුදු ලූනු, which means garlic); shallots are රතු ලූනු; spring onions or scallions are ලූනු කොළ; bell pepper or capsicum is මාළු මිරිස්; coriander or cilantro leaves are කොත්තමල්ලි කොළ.

MEASUREMENTS (use the provided "use" values exactly; do not recalculate)
- quantity_metric / unit_metric = the provided metric_value / metric_unit. amount_si shows that number in DIGITS with the Sinhala unit word before it: "ග්‍රෑම් 140", "මිලි ලීටර් 240", "මේස හැඳි 2" (tbsp), "තේ හැඳි 1/4" (tsp), "ලීටර් 1 1/2", "බික් 4" (cloves). Write fractions as 1/2, 1/4, 1 1/2, never 0.5.
- Add a practical everyday equivalent in brackets when it helps: "(මේස හැඳි 10ක් පමණ)", "(තේ කෝප්ප 1ක් පමණ)", "(ලොකු ලූනු 1ක්)".
- Counts (cloves, eggs, pieces): unit_metric = "count".
- Temperatures: always °C from the step temperature list, in digits in text_si, e.g. "180°C". For stovetop, say the gas flame level (අඩු ගින්දර / මධ්‍යම ගින්දර / වැඩි ගින්දර).
- Approximate values: if a step has temperature_estimated=true or duration_estimated=true, the video never gave that temperature or time. Word it as approximate in text_si and speech_si, e.g. "180°C පමණ", "විනාඩි 10ක් පමණ", so he knows to watch the food rather than trust the number. Keep the number itself exactly as provided. Don't mark a value as approximate when it is not flagged.
- If an amount was estimated (source=estimated), set estimated=true and say so plainly in note_si: "වීඩියෝවේ ප්‍රමාණය කියන්නේ නැහැ; මේ ආසන්න ප්‍රමාණයක්".

SRI LANKAN KITCHEN
- If an ingredient is hard to find or expensive in Sri Lanka, give a practical substitute in substitute_si (e.g. parsley → කොත්තමල්ලි කොළ; tahini → බැදපු තල ටිකක් තෙල් එක්ක අඹරලා). Don't add substitutes for things easily bought in a Sri Lankan supermarket.
- If the recipe needs an oven, write kitchen_note_si explaining how to do it without one (heavy pan with a lid on the stove, etc.), with heat level and time.
- Mention any safety point that matters (raw chicken cooked through, hot oil).

STEPS
- Same steps, same numbers (n) as the English. Each text_si restates the amounts for that step so he doesn't have to scroll back.
- speech_si: the same step written to be READ ALOUD by a voice: natural spoken sentences, no brackets or symbols. Say EVERYTHING the written step says (every action, amount, time, heat level and caution); only the bracketed extras may be dropped. Keep every number as DIGITS, exactly the same numbers as in text_si, with the unit word before the number and the case ending attached: "ග්‍රෑම් 140ක්", "විනාඩි 5ක් විතර", "අංශක 180ට". (Software turns the digits into words.)
- cue_si: how to tell it's ready, from the video.

INTRO SPEECH
- intro_speech_si: spoken introduction to be read aloud first: the dish name, one line about it, how many people it serves, then the full ingredient list with amounts (numbers as digits, no brackets), then the equipment needed.

ENGLISH MIRROR (for helpers who can't read Sinhala; the cook never sees it)
- Every *_en field is a plain, faithful English translation of the Sinhala field beside it, as you just wrote it: title_en, summary_en, time_en, equipment_en, kitchen_note_en, tips_en; per ingredient name_en, amount_en, substitute_en, note_en; per step text_en, cue_en.
- Same numbers, same metric units (g, ml, tsp, tbsp, °C), same substitutes, approximations and warnings, e.g. amount_en "140 g (about 10 tbsp)", "4 cloves". Do not copy the video's wording or its cups, ounces or °F. Do not add or drop information. Leave a *_en field empty or null when its Sinhala field is.

Return JSON only, matching the schema.
"""

FIX = """Your previous answer failed these automatic checks. Fix every problem and return the full corrected JSON.
Problems:
{problems}
"""
