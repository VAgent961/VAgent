// The two reel languages. From 2 Dec 2026 both post every day (Beirut): English 13:30, Lebanese Arabic 19:00. The server
// writes only the English one; the Arabic one (Carla) comes from tools/reel-pipeline. Before that they alternated by day.
export const AR = 'ar-LB', EPOCH = '2026-11-28';
export const TWO_A_DAY = '2026-12-02', SLOT = { en: '13:30', [AR]: '19:00' };
export const langFor = (date) => (date >= TWO_A_DAY ? 'en' : Math.round((Date.parse(date) - Date.parse(EPOCH)) / 864e5) % 2 === 0 ? AR : 'en');
export const langOf = (post) => (post?.lang === AR ? AR : 'en');
export const LANG_NAME = { [AR]: 'Lebanese Arabic', en: 'English' };
// "comment KEYWORD" in either language, anywhere in a caption or line
export const asksFor = (keyword, text) => new RegExp(`(comment\\b|(?:اكتبوا|اكتبي|اكتب|علّقوا|علّقي|علّق|علقوا|علق|كومنت))[^\\n]{0,24}?(?<![\\p{L}\\p{N}])${keyword}(?![\\p{L}\\p{N}])`, 'iu').test(String(text));
export const FOLLOW_SAY = 'Follow us, we share everything here.', FOLLOW_CAPTION = 'Follow us—we share everything here.';
export const ASK_LINE = /^\s*(#|comment\b|اكتب|علّق|علق|كومنت)/i;
