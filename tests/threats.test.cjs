const {test}=require('node:test');
const assert=require('node:assert/strict');
const {rank,level}=require('../threats.js');
const data={items:[
 {id:'cisa-kev-2026-12-30',title:'CISA exploits',date:'2026-12-30',score:96,category:'Exploited vulnerability',status:'Confirmed',sources:[]},
 {id:'apple-ios-2026-12',title:'Apple iOS vulnerability',date:'2026-12-31',score:89,category:'Exploited vulnerability',status:'Reported',sources:[]},
 {id:'apple-safepay-2026-12',title:'Apple SafePay claim',date:'2026-12-21',score:75,category:'Ransomware claim',status:'Unverified claim',sources:[]},
 {id:'google-2026-12',title:'Google confirms data breach',date:'2026-12-29',score:86,category:'Data breach',status:'Confirmed',sources:[]}
]};
const now=new Date('2026-12-31T12:00:00Z');
test('significance sorts above recency',()=>{let items=rank(data.items,{now});assert.equal(items[0].id,'cisa-kev-2026-12-30');assert.equal(items.length,4);assert.equal(level(items[0].score),'Very high');});
test('search and verification filter retain Apple claim',()=>{let items=rank(data.items,{now,query:'Apple',status:'Unverified claim'});assert.equal(items.length,1);assert.equal(items[0].id,'apple-safepay-2026-12');});
test('date range excludes older incidents',()=>{assert.ok(!rank(data.items,{now,days:7}).some(x=>x.id==='apple-safepay-2026-12'));});
test('recent sort and category filters',()=>{assert.equal(rank(data.items,{now,sort:'recent'})[0].id,'apple-ios-2026-12');assert.ok(rank(data.items,{now,category:'Data breach'}).every(x=>x.category==='Data breach'));});
