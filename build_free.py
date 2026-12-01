# SPDX-License-Identifier: Apache-2.0
# -*- coding: utf-8 -*-
"""自由输入训练集：玩家任意动作 → 80–200 字记录体回应。"""
from __future__ import annotations
import json, os, random
from zoo_ai import narrator, rules
from zoo_ai.state import GameState

OUT="data_free"
SYSTEM=("你是「守夜人」，动物园收容矩阵的夜间巡逻系统。只用简体中文；只用给出的数字；不新增设定；"
        "不提 CP、夜次、系统状态或巡逻路径。")
NL=chr(10)
INPUTS=["我蹲下来看地面上的灰","我摸了一下栏杆","我叫了一声老周","我数了数玻璃上的手印","我敲了敲通风管道",
        "我照了照镜子","我翻开签名栏","我关掉手电","我靠在墙上听","我把耳朵贴在玻璃上","我退后两步",
        "我用手电照向笼舍深处","我检查打卡柱","我把手册翻到最后一页","我喊了一声有人吗","我蹲在喷泉边",
        "我抬头看月亮","我数着自己的脚步声","我把手伸进水里","我拍了拍对讲机","我坐在台阶上","我闭上眼",
        "我用手擦掉玻璃上的雾","我看了看手表","我把纸条翻过来","我闻了闻空气","我踢了一脚石子"]

def main():
    rng=random.Random(401); rows=[]
    for i in range(420):
        st=GameState(); st.night=rng.randint(2,7); st.t=rng.randint(0,500)
        st.cp=rng.randint(0,70)
        st.scene=rng.choice(["黑夜状态","猩红状态","扭曲状态"]) if st.night>=5 else "黑夜状态"
        st.location=rng.choice(rules.PARKS+["值班室"])
        text=rng.choice(INPUTS)
        img=rng.choice(narrator.PARK_IMAGERY.get(st.location,narrator.PARK_IMAGERY["值班室"]))
        hand=rng.choice(narrator.HANDS)
        body=(f"{img.format(n=rng.randint(3,17))}" + NL + NL
              + f"你{text[1:] if text.startswith('我') else text}。" + NL + NL
              + rng.choice([f"（手册空白处有新出现的字：*{hand}*）","没有回应。","你听见的第二个脚步声不在记录内。"]))
        prompt=(f"状态：第{st.night}夜 / {st.clock()} / {st.scene} / 位置：{st.location}。"+NL
                +f"玩家输入：{text}。"+NL
                +"以巡逻系统的记录体写 80–200 字回应；不要提 CP、夜次、系统状态、巡逻路径；不要重复同一句。")
        rows.append({"messages":[{"role":"system","content":SYSTEM},
                                 {"role":"user","content":prompt},
                                 {"role":"assistant","content":body}],"meta":{"type":"free","seed":i}})
    random.Random(7).shuffle(rows); k=int(len(rows)*0.08)
    os.makedirs(OUT+"/eval",exist_ok=True)
    for p,rs in ((OUT+"/sft_free.jsonl",rows[:-k]),(OUT+"/eval/sft_free_eval.jsonl",rows[-k:])):
        with open(p,"w",encoding="utf-8") as f:
            for r in rs: f.write(json.dumps(r,ensure_ascii=False)+NL)
        print(p,len(rs))

if __name__=="__main__": main()
