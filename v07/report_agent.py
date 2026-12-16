"""Grounded offline reporting CLI. Rule-based, not an LLM or autonomous trader."""
import argparse,json
from pathlib import Path

def main():
 p=argparse.ArgumentParser();p.add_argument('--results',type=Path,default=Path('results'));p.add_argument('--account',default='10000_hybrid_0_base');p.add_argument('--topic',choices=['all','market','holdings','decisions'],default='all');p.add_argument('--out',type=Path);a=p.parse_args();r=json.loads((a.results/'reports.json').read_text())[a.account];s=['# FinWorld grounded research report',f'Historical account: {a.account} | As of {r["as_of"]}',r['narrative']]
 if a.topic in ['all','market']:s+=['## Risk-budget gates (not probabilities)',*[f'- {k}: {v:.3f}' for k,v in r['market_gates'].items()]]
 if a.topic in ['all','holdings']:s+=['## End-of-history positions',*[f'- {h["code"]}: {h["units"]} units, marked {h["value"]:.2f} RMB, weight {h["weight"]:.2%}' for h in r['holdings']]]
 if a.topic in ['all','decisions']:s+=['## Last recorded targets',*[f'- {h["signal"]} {h["code"]}: target {h["target_weight"]:.2%}, held {h["held_units"]}, target {h["target_units"]}, solver {h["solver"]}' for h in r['last_decisions']],'## Last trades',*[f'- {h["date"]} {h["code"]} {h["side"]} {h["units"]} units at {h["price"]}, fee {h["fee"]}' for h in r['recent_trades']]]
 s+=['Historical research only. No live quote, LLM, recommendation or autonomous trade. Targets and actual fills may differ.'];text='\n\n'.join(s);print(text)
 if a.out:a.out.write_text(text,encoding='utf-8')
if __name__=='__main__':main()
