"""Create figures from summary.csv. Requires matplotlib."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

ROOT=Path(__file__).resolve().parent
LABELS=['Прямой','С примерами','С шагами','Примеры + шаги']


def build():
    rows=list(csv.DictReader((ROOT/'summary.csv').open(encoding='utf-8-sig')))
    models=['qwen3:4b','qwen2.5:0.5b']
    for metric,title,filename in [('passed','Ответы, прошедшие числовые проверки','correctness.png'),
                                   ('positive','Правильные ответы с ненулевой скидкой','positive.png')]:
        fig,ax=plt.subplots(figsize=(8,4.2))
        for offset,model,color in [(-.18,models[0],'#305f8c'),(.18,models[1],'#b77435')]:
            data=[r for r in rows if r['model']==model]
            values=[100*int(r[metric])/int(r['n']) for r in data]
            bars=ax.bar([i+offset for i in range(4)],values,.34,label=model,color=color)
            ax.bar_label(bars,labels=[f'{v:.1f}%' for v in values],fontsize=9,padding=3)
        ax.set_xticks(range(4),LABELS,fontsize=10)
        ax.set_ylim(0,115);ax.set_yticks(range(0,101,20));ax.set_ylabel('Доля ответов, %')
        ax.set_title(title,fontsize=12);ax.legend(loc='upper right',fontsize=9)
        ax.spines[['top','right']].set_visible(False);ax.grid(axis='y',alpha=.2);ax.set_axisbelow(True)
        fig.tight_layout();fig.savefig(ROOT/filename,dpi=180);plt.close(fig)


if __name__=='__main__':
    build()
