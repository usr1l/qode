"""Deterministic small-input checks from independent exhaustive reference methods.

These Codex-authored oracles favor transparent exhaustive work over optimization.
They are development fixtures, not a blind comparison against a hosted-model run.
"""
from collections import Counter
from itertools import combinations, product
import random


def add_generated(cases, seed=20261120, count=24):
    rng = random.Random(seed)

    def add(number, args, expected):
        cases[str(number)]['checks'].append((args, expected))

    for _ in range(count):
        values = [rng.randint(-4,4) for _ in range(rng.randint(1,9))]
        heights = [rng.randrange(7) for _ in range(rng.randint(2,9))]
        text = ''.join(rng.choice('abc') for _ in range(rng.randint(1,8)))
        pair_sums=Counter(values[i]+values[j] for i,j in combinations(range(len(values)),2))
        unique=[value for value,frequency in pair_sums.items() if frequency==1]
        if unique:
            target=unique[0]
            pair=next([i,j] for i,j in combinations(range(len(values)),2) if values[i]+values[j]==target)
            add(1,[values,target],pair)
            ordered=sorted(values)
            pair=next([i+1,j+1] for i,j in combinations(range(len(values)),2) if ordered[i]+ordered[j]==target)
            add(167,[ordered,target],pair)
        other=''.join(rng.choice('abc') for _ in range(len(text)))
        add(242,[text,other],sorted(text)==sorted(other))
        small=text[:rng.randint(1,len(text))]
        add(567,[small,other],any(sorted(other[i:i+len(small)])==sorted(small) for i in range(len(other)-len(small)+1)))
        replacements=rng.randrange(3)
        add(424,[text.upper(),replacements],max(j-i for i in range(len(text)) for j in range(i+1,len(text)+1) if j-i-max(Counter(text[i:j]).values())<=replacements))
        add(217,[values],any(values[i]==values[j] for i,j in combinations(range(len(values)),2)))
        add(238,[values],[__import__('math').prod(values[:i]+values[i+1:]) for i in range(len(values))])
        add(128,[values],max(sum(1 for _ in take_consecutive(x,set(values))) for x in values))
        add(11,[heights],max(min(heights[i],heights[j])*(j-i) for i,j in combinations(range(len(heights)),2)))
        add(42,[heights],sum(min(max(heights[:i+1]),max(heights[i:]))-h for i,h in enumerate(heights)))
        add(84,[heights],max(min(heights[i:j])*(j-i) for i in range(len(heights)) for j in range(i+1,len(heights)+1)))
        add(121,[heights],max([0]+[heights[j]-heights[i] for i,j in combinations(range(len(heights)),2)]))
        k=rng.randint(1,len(values))
        add(239,[values,k],[max(values[i:i+k]) for i in range(len(values)-k+1)])
        add(739,[heights],[next((j-i for j in range(i+1,len(heights)) if heights[j]>h),0) for i,h in enumerate(heights)])
        add(215,[values,k],sorted(values,reverse=True)[k-1])
        add(3,[text],max(j-i for i in range(len(text)) for j in range(i+1,len(text)+1) if len(set(text[i:j]))==j-i))
        add(647,[text],sum(text[i:j]==text[i:j][::-1] for i in range(len(text)) for j in range(i+1,len(text)+1)))
        add(5,[text],max(j-i for i in range(len(text)) for j in range(i+1,len(text)+1) if text[i:j]==text[i:j][::-1]))
        add(53,[values],max(sum(values[i:j]) for i in range(len(values)) for j in range(i+1,len(values)+1)))
        add(152,[values],max(__import__('math').prod(values[i:j]) for i in range(len(values)) for j in range(i+1,len(values)+1)))
        add(15,[values],sorted(set(tuple(sorted(triple)) for triple in combinations(values,3) if sum(triple)==0)))
        sequences=[tuple(values[i] for i in range(len(values)) if mask>>i&1) for mask in range(1<<len(values))]
        add(300,[values],max(len(s) for s in sequences if all(a<b for a,b in zip(s,s[1:]))))
        positive=[abs(x)+1 for x in values]
        totals={sum(positive[i] for i in range(len(positive)) if mask>>i&1) for mask in range(1<<len(positive))}
        add(416,[positive],sum(positive)%2==0 and sum(positive)//2 in totals)
        coins=sorted(set(rng.randint(1,6) for _ in range(3)));amount=rng.randrange(15)
        reachable={0};answer=-1
        for used in range(amount+1):
            if amount in reachable:
                answer=used;break
            reachable={x+c for x in reachable for c in coins if x+c<=amount}
        add(322,[coins,amount],answer)
        digits=''.join(rng.choice('0123') for _ in range(rng.randint(1,7)))
        def decode(s):
            if not s:return 1
            if s[0]=='0':return 0
            return decode(s[1:])+(decode(s[2:]) if len(s)>1 and 10<=int(s[:2])<=26 else 0)
        add(91,[digits],decode(digits))
        nonnegative=[abs(x) for x in values];target=rng.randint(-8,8)
        add(494,[nonnegative,target],sum(sum(x*sign for x,sign in zip(nonnegative,signs))==target for signs in product((-1,1),repeat=len(values))))
        add(198,[nonnegative],max(sum(nonnegative[i] for i in range(len(values)) if mask>>i&1) for mask in range(1<<len(values)) if not mask&(mask<<1)))
        a,b=rng.randint(-100000,100000),rng.randint(-100000,100000)
        add(371,[a,b],a+b)
        a,b=abs(a),abs(b)
        add(43,[str(a),str(b)],str(a*b))
        add(191,[a],bin(a).count('1'))
        add(190,[a],int(f'{a:032b}'[::-1],2))
        n=rng.randrange(30);missing=rng.randrange(n+1);items=[i for i in range(n+1) if i!=missing];rng.shuffle(items)
        add(268,[items],missing)


def take_consecutive(start, values):
    while start in values:
        yield start
        start+=1
