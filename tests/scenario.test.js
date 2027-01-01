const assert = require('node:assert/strict');
const test = require('node:test');
const {scenarios,ranking} = require('../src/scenario.js');
test('different contexts change the first check',()=>{
  assert.deepEqual(['evening','parking','restriction','quiet'].map(k=>ranking(k,0)[0].id),['god','gir','mai','gir']);
});
test('effect halves in 15 minutes and ranking stays sorted',()=>{
  for(const key of Object.keys(scenarios)){
    const initial=ranking(key,0);
    const later=ranking(key,15);
    for(const r of later) assert.equal(r.lift,initial.find(i=>i.id===r.id).lift/2);
    assert.equal(new Set(later.map(r=>r.id)).size,4);
    assert.ok(later.every((r,i)=>i===0||r.score<=later[i-1].score));
  }
});
test('quiet case remains unchanged and old reports diminish',()=>{
  assert.deepEqual(ranking('quiet',0),ranking('quiet',60));
  assert.equal(ranking('evening',60)[0].id,'gir');
});
test('invalid time and unknown source are rejected',()=>{
  for(const a of [-1,61,NaN]) assert.throws(()=>ranking('quiet',a),RangeError);
  assert.throws(()=>ranking('invalid',0),RangeError);
});
