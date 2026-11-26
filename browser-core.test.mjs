import test from 'node:test';
import assert from 'node:assert/strict';
import { activeOn, centralDay, exclusiveEnd, matches, toggleBookmark, httpsUrl } from '../public/core.mjs';
test('three calendar days, never republish on the fourth',()=>{
  const item={addedOn:'2026-11-26'};
  assert.equal(exclusiveEnd(item.addedOn),'2026-11-29');
  assert.equal(activeOn(item,'2026-11-25'),false);
  for(const day of ['2026-11-26','2026-11-27','2026-11-28'])assert.equal(activeOn(item,day),true);
  assert.equal(activeOn(item,'2026-11-29'),false);
  assert.equal(activeOn({addedOn:'2026-02-31'},'2026-03-02'),false);
});
test('Central days across daylight saving',()=>{
  assert.equal(centralDay(new Date('2026-03-08T05:59:00Z')),'2026-03-07');
  assert.equal(centralDay(new Date('2026-03-08T06:01:00Z')),'2026-03-08');
  assert.equal(centralDay(new Date('2026-03-09T04:59:00Z')),'2026-03-08');
  assert.equal(centralDay(new Date('2026-03-09T05:01:00Z')),'2026-03-09');
});
test('search across fields, combining category and author',()=>{
  const a={title:'Café life',author:'One',summary:'Art in winter',category:'Art'};
  assert.equal(matches(a,{query:'CAFE winter',category:'Art',author:'One'}),true);
  assert.equal(matches(a,{query:'winter',author:'Two'}),false);
});
test('bookmark survives feed expiration and can be removed',()=>{
  const a={addedOn:'2026-11-26',id:'stable',url:'https://example.com'};
  const saved=toggleBookmark([],a);
  assert.equal(saved[0].url,a.url);
  assert.equal(activeOn(saved[0],'2026-12-01'),false);
  assert.deepEqual(toggleBookmark(saved,a),[]);
});
test('reject non-HTTPS, relative and credentialed URLs',()=>{
  for(const url of ['javascript:alert(1)','http://example.com','//example.com','https://x:y@example.com'])assert.equal(httpsUrl(url),null);
  assert.equal(httpsUrl('https://example.com/a'),'https://example.com/a');
});
test('interest feed matches any included phrase and honors exclusions',async()=>{
  const {listTerms,matchesInterest}=await import('../public/core.mjs');
  const rules={topics:['The Art of Living','Through the Artist’s Eyes'],authors:listTerms('Maria Popova, Seth Godin'),include:listTerms('art, creative practice'),exclude:listTerms('podcast, C++')};
  const article={title:'Café art and solitude',author:'Maria Popova',category:"Through the Artist's Eyes"};
  assert.equal(matchesInterest(article,rules),true);
  assert.equal(matchesInterest({...article,title:'Cart repairs'},rules),false);
  assert.equal(matchesInterest({...article,summary:'A podcast featuring art'},rules),false);
  assert.equal(matchesInterest({...article,summary:'Art and C++'},rules),false);
  assert.equal(matchesInterest({...article,author:'Other'},rules),false);
  assert.equal(matchesInterest({...article,category:'The World Today'},rules),false);
  assert.equal(matchesInterest({...article,author:'Seth Godin',title:'The Creative Practice'},rules),true);
});
