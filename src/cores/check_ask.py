import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ab_hub
CASES = [
 ("go的过去式","went"),("child的复数","children"),("good的比较级","better"),
 ("bad的最高级","worst"),("苹果的量词","一个苹果"),("一__桌子","一张桌子"),
 ("把 hello 变大写","HELLO"),("把 HELLO 变小写","hello"),
 ("mā去掉声调","ma"),("b的下一个","c"),("9的下一个","10"),
 ("原样复述：核壳只开路由器","核壳只开路由器"),
 ("表里 1->10, 2->20, 3->30 查2","20"),
 ("2026-12-26是星期几","星期六"),("2026-12-26加10天","2027-01-05"),
 ("2026-01-01和2026-12-26相差几天","359"),
 ("十进制255转二进制","11111111"),("二进制1010转十进制","10"),
 ("十六进制ff转十进制","255"),("5公里换成英里","3.106"),
 ("100摄氏度换成华氏度","212"),("1斤换成克","500"),("70公斤换成磅","154.3"),
 ("把 3 1 4 1 5 9 排序","1, 1, 3, 4, 5, 9"),
 ("5 2 8 1从大到小","8, 5, 2, 1"),("3 1 4 1 5的中位数","3"),
 ("1 2 3 4求和","10"),("2 4 6 8的平均","5"),
 ("1011里1的个数是奇偶","奇"),("200的15%","30"),
 ("根号144","12"),("2的10次方","1024"),("12的平方","144"),
 ("3+4*5等于多少","23"),("(3+4)*5","35"),("5 km 等于多少 mi","3.106"),
 ("MOV 5 ADD 3 SUB 2 终值多少","6"),
 ("在文本「核壳是大模型调度小核执行。验算门先验后放行。」中找「验算门」","验算门先验后放行"),
 ("用 operation、permitted、oppress 的字母组成最长的英语单词","disproportionates"),
 ("用 listen 的字母拼最长的单词","6"),
 ("解数独:530070000600195000098000060800060003400803001700020006060000280000419005000080079","534678912672195348"),
]
fails=[]
for q,want in CASES:
    r=ab_hub.call({"op":"ASK","q":q})
    got=str(r.get("answer") or r.get("result") or r.get("past") or r.get("value") or r)
    ok=r.get("ok") and want in got and r.get("route")!="不在域内"
    print(("PASS" if ok else "FAIL"),q,"->",got[:80],"|",r.get("route"))
    if not ok: fails.append(q)
# refusal honesty stays
for q in ["写一首诗","帮我写个汇编程序","今天天气怎么样","翻译这句话"]:
    r=ab_hub.call({"op":"ASK","q":q})
    ok=r.get("route") in ("不在域内","工具层")
    print(("PASS" if ok else "FAIL"),q,"->",r.get("route"))
    if not ok: fails.append(q)
print(f"{len(CASES)+4-len(fails)}/{len(CASES)+4}")
sys.exit(1 if fails else 0)
