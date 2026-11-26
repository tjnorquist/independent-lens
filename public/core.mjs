export const zone = 'America/Chicago';
const datePattern = /^\d{4}-\d{2}-\d{2}$/;
const zoneFormatter = new Intl.DateTimeFormat('en-CA', {
  timeZone: zone, year: 'numeric', month: '2-digit', day: '2-digit'
});
export function centralDay(date = new Date()) {
  const parts = Object.fromEntries(zoneFormatter.formatToParts(date).map(p=>[p.type,p.value]));
  return [parts.year,parts.month,parts.day].join('-');
}
export function exclusiveEnd(day) {
  if (!datePattern.test(day ?? '')) return '';
  const date = new Date(day + 'T00:00:00.000Z');
  if (!Number.isFinite(+date) || date.toISOString().slice(0,10) !== day) return '';
  date.setUTCDate(date.getUTCDate()+3);
  return date.toISOString().slice(0,10);
}
export function activeOn(article,today) {
  const end = exclusiveEnd(article?.addedOn);
  return !!end && article.addedOn <= today && today < end;
}
export function httpsUrl(value) {
  if (typeof value !== 'string') return null;
  try {const url=new URL(value);return url.protocol === 'https:' && !url.username && !url.password ? url.href : null;}
  catch {return null;}
}
export function matches(article,{query='',category='',author=''}={}) {
  if (category && article.category!==category || author && article.author!==author) return false;
  const normalize = s=>s.normalize('NFKD').replace(/\p{Diacritic}/gu,'').toLowerCase();
  const hay=normalize([article.title,article.author,article.summary,article.why,article.category].filter(x=>typeof x==='string').join(' '));
  return normalize(query.trim()).split(/\s+/).every(word=>hay.includes(word));
}
export function toggleBookmark(items,article) {
  return items.some(item=>item.id===article.id)
    ? items.filter(item=>item.id!==article.id)
    : [{...article,savedAt:new Date().toISOString()},...items];
}


const plain = value => String(value??'').normalize('NFKD').replace(/\p{Diacritic}/gu,'').toLowerCase().replace(/[’‘]/g,"'").replace(/\s+/g,' ').trim();
export function listTerms(value) {
  return [...new Set(String(value??'').split(',').map(plain).filter(Boolean))];
}
function containsPhrase(haystack, term) {
  const literal=term.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
  return new RegExp('(^|[^\\p{L}\\p{N}])'+literal+'(?=$|[^\\p{L}\\p{N}])','u').test(haystack);
}
export function matchesInterest(article,interest) {
  if(!interest)return true;
  if(interest.topics?.length && !interest.topics.map(plain).includes(plain(article.category)))return false;
  if(interest.authors?.length && !interest.authors.includes(plain(article.author)))return false;
  const content=plain([article.title,article.author,article.summary,article.why,article.category,article.format].filter(x=>typeof x==='string').join(' '));
  if(interest.include?.length && !interest.include.some(term=>containsPhrase(content,term)))return false;
  return !(interest.exclude?.some(term=>containsPhrase(content,term)));
}
