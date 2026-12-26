import os, sys
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,os.path.dirname(HERE))
import importlib.util
def load(name):
    spec=importlib.util.spec_from_file_location(name, os.path.join(HERE,name+".py"))
    m=importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m
exam=load("exam_core"); vocab=load("zh_vocab_core")
ok=0; total=0
def check(cond,label):
    global ok,total; total+=1
    if cond: ok+=1
    else: print("FAIL",label)
# 目录全量验算
cat=exam.build_catalog()
for i,e in enumerate(cat):
    r=exam.exam(dict(template="catalog_entry",index=i))
    assert r["verified"], e
check(len(cat)>1000,f"catalog {len(cat)}")
print("catalog entries",len(cat),"all verified")
r=exam.exam(dict(template="list")); check(r["result"]["template_count"]>=35,"templates")
check(exam.exam(dict(template="quad_discriminant",a=1,b=-5,c=6))["result"]["discriminant"]==1,"disc")
check(exam.exam(dict(template="dictation",line="床前明月光"))["result"]=="疑是地上霜","dictation")
check(exam.exam(dict(template="codon_aa",codon="AUG"))["result"].startswith("甲硫氨酸"),"codon")
check(exam.exam(dict(template="timezone_calc",lon1=120,hour1=12,lon2=0))["result"]["hour2"]==4,"tz")
for bad in [dict(template="作文"),dict(template="idiom_meaning",word="不存在的成语啊"),
            dict(template="trig_special",degrees=37)]:
    try: exam.exam(bad); check(False,f"should reject {bad}")
    except ValueError: check(True,"reject")
v=vocab.zh_vocab(dict(rule="list"))["result"]
print("vocab",v)
check(v["vocab_size"]>300000,"vocab size")
check(v["idiom_count"]>20000,"idioms")
r=vocab.zh_vocab(dict(rule="lookup",word="中国"))["result"]
check(r["freq"]>0 and r["rank"]<1000,"lookup 中国")
check(vocab.zh_vocab(dict(rule="idiom_check",word="画蛇添足"))["result"]["is_idiom"],"idiom")
seg=vocab.zh_vocab(dict(rule="segment",text="我爱北京天安门"))["result"]["segments"]
print("segment",seg); check("".join(seg)=="我爱北京天安门","segment join")
check(vocab.zh_vocab(dict(rule="prefix",prefix="高考"))["result"]["total"]>0,"prefix")
try: vocab.zh_vocab(dict(rule="lookup",word="龘龘龘不存在")); check(False,"vocab reject")
except ValueError: check(True,"vocab reject")
print(f"{ok}/{total}")
sys.exit(0 if ok==total else 1)
