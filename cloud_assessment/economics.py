"""Comparable monthly cost schedules using decimal arithmetic."""
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
from cloud_assessment.domain import AssessmentError, nonempty

CENT=Decimal("0.01")

def money(value: Any, label: str) -> Decimal:
    if isinstance(value,bool) or not isinstance(value,(int,float,str,Decimal)):
        raise AssessmentError(f"{label}: cost must be a non-negative finite amount")
    try: d=Decimal(str(value))
    except (InvalidOperation,ValueError): raise AssessmentError(f"{label}: invalid amount")
    if not d.is_finite() or d<0:
        raise AssessmentError(f"{label}: cost must be non-negative and finite")
    return d.quantize(CENT,rounding=ROUND_HALF_UP)

def fmt(n:Decimal)->str:
    return str(n.quantize(CENT,rounding=ROUND_HALF_UP))

def parts(value:dict,label:str)->Decimal:
    if not isinstance(value,dict) or not value:
        raise AssessmentError(f"{label}: explicit cost categories required (zero may be stated)")
    return sum((money(v,f"{label}.{k}") for k,v in value.items()),Decimal(0))

def compare_cost(payload:dict)->dict:
    """Compare equal horizons. All recurring/transition costs are explicitly supplied."""
    if not isinstance(payload,dict):raise AssessmentError("Cost input must be an object")
    currency=payload.get("currency")
    if not nonempty(currency) or len(currency)!=3 or currency.upper()!=currency:
        raise AssessmentError("currency must be a three-letter uppercase code")
    if not nonempty(payload.get("comparison_basis")):
        raise AssessmentError("comparison_basis (demand, service level, horizon) is required")
    if not nonempty(payload.get("cost_basis")) or payload["cost_basis"] not in {"cash","allocated","fully_loaded"}:
        raise AssessmentError("cost_basis must be cash, allocated or fully_loaded")
    horizon=payload.get("horizon_months")
    if not isinstance(horizon,int) or isinstance(horizon,bool) or not 1<=horizon<=240:
        raise AssessmentError("horizon_months must be 1–240")
    baseline=payload.get("baseline_monthly")
    if not isinstance(baseline,list) or len(baseline)!=horizon:
        raise AssessmentError("baseline_monthly must cover every month of the horizon")
    baseline_cost=[parts(m,f"baseline_monthly[{i}]") for i,m in enumerate(baseline,1)]
    baseline_total=sum(baseline_cost,Decimal(0))
    options=payload.get("options")
    if not isinstance(options,list) or not options:
        raise AssessmentError("At least one option is required")
    seen=set();results=[]
    for opt in options:
        if not isinstance(opt,dict) or not nonempty(opt.get("candidate_id")) or not nonempty(opt.get("scenario")):
            raise AssessmentError("Each option requires candidate_id and scenario")
        key=(opt["candidate_id"],opt["scenario"])
        if key in seen:raise AssessmentError(f"Duplicate option {key}")
        seen.add(key)
        months=opt.get("monthly")
        if not isinstance(months,list) or len(months)!=horizon:raise AssessmentError(f"{key}: monthly schedule must cover horizon")
        if not isinstance(opt.get("assumptions"),list) or not opt["assumptions"]:
            raise AssessmentError(f"{key}: assumptions are required (prices, discount, demand and transition basis)")
        if opt.get("unconfirmed_discount_included") is not False:
            raise AssessmentError(f"{key}: explicitly exclude unconfirmed discounts")
        cumulative=Decimal(0);bc=Decimal(0);series=[];breakeven=None;first_saving=None;went_negative=False
        total_buckets={k:Decimal(0) for k in ("source_remaining","target_running","transition","exit_costs")}
        for i,(m,b) in enumerate(zip(months,baseline_cost),1):
            if not isinstance(m,dict) or set(m)!=set(total_buckets):
                raise AssessmentError(f"{key} month {i}: supply source_remaining, target_running, transition, exit_costs")
            values={k:parts(m[k],f"{key} month {i}.{k}") for k in total_buckets}
            for k,v in values.items():total_buckets[k]+=v
            month=sum(values.values(),Decimal(0));cumulative+=month;bc+=b;delta=bc-cumulative
            if delta<0:went_negative=True
            if delta>0 and first_saving is None:first_saving=i
            if went_negative and delta>=0 and breakeven is None:breakeven=i
            series.append({"month":i,"baseline":fmt(b),"candidate":fmt(month),"cumulative_baseline":fmt(bc),
                           "cumulative_candidate":fmt(cumulative),"cumulative_delta":fmt(delta)})
        start=opt.get("steady_state_from_month")
        if start is not None and (not isinstance(start,int) or isinstance(start,bool) or not 1<=start<=horizon):
            raise AssessmentError(f"{key}: steady_state_from_month out of horizon")
        # A declared steady-state month is a run rate assumption, not a measured outcome.
        runrate=None
        if start is not None:
            m=months[start-1]
            if parts(m["transition"],"steady transition")!=0 or parts(m["exit_costs"],"steady exit")!=0:
                raise AssessmentError(f"{key}: selected steady-state month contains transition/exit costs")
            runrate=fmt(parts(m["source_remaining"],"steady source")+parts(m["target_running"],"steady target"))
        results.append({"candidate_id":key[0],"scenario":key[1],"assumptions":opt["assumptions"],
                        "total":fmt(cumulative),"delta_vs_baseline":fmt(baseline_total-cumulative),
                        "first_cumulative_saving_month":first_saving,"break_even_month_after_deficit":breakeven,
                        "steady_state_monthly_run_rate":runrate,"totals_by_category":{k:fmt(v) for k,v in total_buckets.items()},
                        "monthly_series":series})
    return {"schema_version":"2.0","currency":currency,"comparison_basis":payload["comparison_basis"],
            "cost_basis":payload["cost_basis"],"horizon_months":horizon,"baseline_total":fmt(baseline_total),
            "options":results,"note":"Forecast based on supplied costs; not realised savings or proof of cash avoidability."}
