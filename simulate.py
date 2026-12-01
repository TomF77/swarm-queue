"""Synthetic policy comparison; no live data or inference about real ROI."""
import random, json, statistics
# Legacy formula: equal priority and affinity, max deposit with no scheduled decay.
# Both policies see the same latent potential outcomes per step; only chosen outcome observed.
def run(seed,policy,scenario,steps=400):
    env=random.Random(seed); rng=random.Random(seed+100000)
    strength=[0.,0.]; s=[[0.,0.] for _ in range(2)]; f=[[0.,0.] for _ in range(2)]
    successes=0; post=0
    for i in range(steps):
        project=env.randrange(2)
        probs=([.85,.35] if project==0 else [.35,.85]) if scenario=='context' else ([.85,.35] if i<steps//2 else [.35,.85]) if scenario=='drift' else [.7,.7]
        outcomes=[env.random()<p for p in probs]
        if policy=='legacy':
            score=[.25*x+.1 for x in strength]
            choice=max(range(2),key=lambda j:score[j]) if rng.random()<.8 else rng.choices(range(2),weights=score)[0]
            strength[choice]=max(strength[choice],1. if outcomes[choice] else .01)
        elif policy=='static': choice=0
        else:
            for j in range(2):
                s[project][j]*=2**(-1/30);f[project][j]*=2**(-1/30)
            scores=[(1+s[project][j])/(2+s[project][j]+f[project][j]) for j in range(2)]
            criterion=[s[project][j]+f[project][j] for j in range(2)] if rng.random()<.2 else [-x for x in scores]
            choice=rng.choice([j for j in range(2) if criterion[j]==min(criterion)])
            (s if outcomes[choice] else f)[project][choice]+=1
        successes+=outcomes[choice]
        if i>=steps//2: post+=outcomes[choice]
    return successes/steps,post/(steps//2)

def main():
    results={}
    for scenario in ('context','drift','null'):
        results[scenario]={}
        for policy in ('static','legacy','evidence'):
            runs=[run(seed,policy,scenario) for seed in range(100)]
            results[scenario][policy]={'mean_acceptance':round(statistics.mean(x[0] for x in runs),4),'mean_second_half':round(statistics.mean(x[1] for x in runs),4),'sd_across_seeds':round(statistics.stdev(x[0] for x in runs),4)}
    print(json.dumps({'synthetic':True,'seeds':100,'steps_per_run':400,'results':results},indent=2))
if __name__=='__main__': main()
