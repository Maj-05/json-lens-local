const test = require('node:test')
const assert = require('node:assert/strict')
const {parse, format, compare, limit} = require('../lens')
const diff = (a,b)=>compare(parse(a),parse(b))
test('order and index',()=>{
  assert.deepEqual(diff('{"x":1,"y":2}','{"y":2,"x":1}'),[])
  assert.deepEqual(diff('[1,2]','[2,1,3]').map(r=>r.path),['/0','/1','/2'])
})
test('null and missing',()=>{
  assert.deepEqual(diff('{"a":null}','{"b":null}'),[
    {op:'remove',path:'/a',before:null},{op:'add',path:'/b',after:null}])
  assert.equal(diff('null','false')[0].op,'type')
  assert.equal(diff('1','2')[0].path,'')
})
test('pointer and inherited keys',()=>{
  const data = '{"__proto__":{"polluted":1},"constructor":null,"~/":1,"":2}'
  assert.deepEqual(diff('{}',data).map(r=>r.path),['/','/__proto__','/constructor','/~0~1'])
  assert.equal({}.polluted,undefined)
})
test('syntax, duplicates and numbers',()=>{
  for(const input of ['{','{"a":1,"\\u0061":2}','1e900','1e-999','9007199254740993','1.00000000000000001'])
    assert.throws(()=>parse(input))
  assert.equal(format('[1.20e2]'),'[\n  120\n]')
})
test('bounds',()=>{
  assert.throws(()=>parse(' '.repeat(limit)+'1'))
  assert.throws(()=>parse('['.repeat(65)+']'.repeat(65)))
  assert.throws(()=>compare([],Array(501).fill(0)))
  const key = 'x'.repeat(2000)
  assert.throws(()=>compare({[key]:[]},{[key]:Array(300).fill(0)}))
})
test('structure allowlist and independent view',()=>{
  const {filter,structure} = require('../lens')
  const changes = diff('{}','{"":null,"~/":"<img src=x>","__proto__":{"secret":true}}')
  const original = JSON.stringify(changes)
  assert.deepEqual(filter(changes,'~0~1','add'),[changes[2]])
  assert.deepEqual(filter(changes,'~0~1','remove'),[])
  assert.deepEqual(structure(changes),['/','/__proto__','/~0~1'].map(path=>({op:'add',path})))
  assert.equal(JSON.stringify(changes),original)
  const root = diff('null','[]')
  assert.deepEqual(filter(root,'""','type'),root)
  assert.deepEqual(structure(root),[{op:'type',path:''}])
  assert.deepEqual(filter(changes,'""',''),[])
})

const {replay} = require('../lens')
function verify(a,b) {
  const report = JSON.stringify(diff(a,b))
  assert.deepEqual(JSON.parse(replay(a,b,report)),parse(b))
}
test('replay roots, equality and suffix operations',()=>{
  verify('1','2')
  verify('null','{"":false}')
  verify('{"x":1,"y":2}','{"y":2,"x":1}')
  verify('[[1,2,3],[0],[],3,4,5]','[[2],[1,2,3],[null]]')
  verify('[]',JSON.stringify(Array.from({length:500},(_,i)=>i)))
})
test('replay own properties and pointer escapes',()=>{
  verify('{"":{"~1/":[0,1,2]},"constructor":1}',
    '{"":{"~1/":[1]},"__proto__":{"polluted":true},"prototype":null}')
  verify('{"__proto__":{"a":1}}','{"__proto__":{"a":2}}')
  assert.equal({}.polluted,undefined)
})
test('reject invalid, stale, oversized and structure-only reports',()=>{
  const a = '[1,2,3]', b = '[4]'
  const rows = diff(a,b)
  for (const change of [{op:'move'},{path:'/01'},{path:'/~2'},{before:null}]) {
    const bad = rows.slice()
    bad[2] = {...bad[2],...change}
    assert.throws(()=>replay(a,b,JSON.stringify(bad)))
  }
  assert.throws(()=>replay(a,b,JSON.stringify(require('../lens').structure(rows))))
  assert.throws(()=>replay(a,'[]',JSON.stringify(rows)))
  assert.throws(()=>replay(a,b,' '.repeat(524289)))
  assert.throws(()=>replay('[]',JSON.stringify(Array(501).fill(1)),'[]'))
  assert.throws(()=>replay(' '.repeat(limit+1),b,'[]'))
  verify(a,b)
})
