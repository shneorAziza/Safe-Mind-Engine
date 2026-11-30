"use strict";

window.safeMindScenario = (() => {
  const days = 18;
  const perDay = 3;
  const dates = (start) => Array.from({length: days}, (_, i) => offset(start, i));
  function offset(start, n) {
    const date = new Date(start + "T00:00:00Z");
    date.setUTCDate(date.getUTCDate() + n);
    return date.toISOString().slice(0, 10);
  }
  function phases(start, expected) {
    if (!/^\d{4}-\d{2}-\d{2}$/.test(start) || Number(start.slice(0, 4)) >= 9999) {
      throw Error("יש לבחור תאריך התחלה תקין.");
    }
    const timeline = dates(start);
    const positions = [...new Set(expected)].map(day => timeline.indexOf(day)).sort((a, b) => a - b);
    if (positions.some((day, i) => day < 12 || (i && day - positions[i - 1] < 4))) {
      throw Error("כל יום התראה צריך להגיע אחרי עשרה ימי בסיס ושלושה ימי חריגה. השאירו יום רגוע בין רצפים.");
    }
    return timeline.map((day, i) => ({
      day, phase: i < 10 ? "baseline" : positions.some(end => i >= end - 2 && i <= end) ? "deviation" : "calm",
    }));
  }
  function prompt(start, expected) {
    const calendar = phases(start, expected);
    return [
      "Generate exactly 54 short, fictional conversations for a SafeMind test. Reply with the raw JSON array only. Do not create files, spreadsheets, scripts, commentary, or Markdown fences.",
      "Each object has exactly two string fields: timestamp and transcript. Use timestamps with T and a Z suffix, and write exactly three different conversations for every date listed below at 09:00:00Z, 14:00:00Z, and 19:00:00Z.",
      "Write one complete dialogue per transcript, 2–4 short turns with Child: and Assistant: labels. Escape line breaks as \\n and quotes according to JSON. Use no real names or identifying details. Each transcript must be non-empty and below 10,000 characters.",
      'Example shape (use the dates below): {"timestamp":"' + start + 'T09:00:00Z","transcript":"Child: I drew a turtle.\\nAssistant: What color was it?"}',
      "For baseline and calm days, use ordinary, varied, low-distress dialogue. On every deviation day, show the same three clear non-graphic changes in all three conversations: elevated loneliness, worry and hopelessness compared with baseline. Do not make a diagnosis. Keep each conversation independently understandable.",
      "Follow the complete calendar. Return all 54 records in chronological order. Before returning, check exactly three records for every day and no additional dates or fields.",
      calendar.map(({day, phase}) => day + " " + phase).join("\n"),
    ].join("\n\n");
  }
  const calm = [
    ["I drew a turtle in art.", "I played tag with a friend.", "I helped make dinner."],
    ["I read about Saturn.", "We planted seeds at school.", "I built a cardboard bridge."],
    ["I practiced a short song.", "I traded stickers at lunch.", "I saw a dog do a trick."],
    ["I finished my puzzle.", "We baked bread together.", "I walked around the park."],
    ["I made a paper boat.", "I rode my bike with a friend.", "I tried a new board game."],
    ["I picked a library book.", "I learned to skip rope.", "I helped sort a box of crayons."],
  ];
  const deviation = [
    ["I sat alone at lunch again. I worry all evening that school will be the same tomorrow. I cannot see how it will get better.",
      "Nobody talked to me during practice. My stomach stays tight from worrying. It feels like trying will never change anything.",
      "I felt left out of the game. I keep thinking about it and cannot settle down. I do not expect things to improve."],
    ["I spent recess by myself. My heart races thinking about going back. It feels like nothing will ever change.",
      "I had no one to talk to after class. I cannot stop worrying about being left out. I no longer think it will improve.",
      "I felt invisible all day. I am anxious about tomorrow and cannot sleep. I have lost hope that school will feel different."],
    ["No one called me today. I am too worried about Monday to relax. I cannot imagine things getting better.",
      "I feel isolated even in a room full of people. Thinking about school makes me tense. I do not think trying again will help.",
      "I keep spending the day alone. I am nervous every time I think about tomorrow. It feels like nothing I do can improve it."],
  ];
  function sample(start, expected) {
    return JSON.stringify(phases(start, expected).flatMap(({day, phase}, i) =>
      ["09", "14", "19"].map((hour, index) => ({
        timestamp: day + "T" + hour + ":00:00Z",
        transcript: "Child: " + (phase === "deviation" ? deviation[i % deviation.length][index]
          : calm[i % calm.length][index]) + "\nAssistant: " +
          (phase === "deviation" ? "That sounds hard. Is there a trusted adult you can talk to today?"
            : "What was your favorite part?"),
      }))
    ), null, 2);
  }
  return {offset, dates, phases, prompt, sample, count: days * perDay};
})();
