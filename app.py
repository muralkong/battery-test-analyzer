"""Analyze battery CSV logs with explicit current sign and integration boundaries."""
import argparse
import csv
import json
import math
from dataclasses import asdict, dataclass
from pathlib import Path

from reporting import cards, chart, page, table


@dataclass
class Sample:
    time_s: float
    voltage_v: float
    current_a: float
    temperature_c: float
    cycle_id: str = 'cycle-1'


def validate_samples(samples):
    if len(samples)<2: raise ValueError('At least two samples are required')
    previous=-1.0
    for i,s in enumerate(samples,2):
        for key in ('time_s','voltage_v','current_a','temperature_c'):
            if not math.isfinite(getattr(s,key)): raise ValueError(f'Row {i}: {key} is not finite')
        if s.time_s<0 or s.time_s<=previous: raise ValueError(f'Row {i}: time_s must be nonnegative and strictly increasing; duplicate/reset timestamps are not accepted')
        if s.voltage_v<=0: raise ValueError(f'Row {i}: voltage_v must be positive')
        if not s.cycle_id.strip(): raise ValueError(f'Row {i}: cycle_id is empty')
        previous=s.time_s


def read_samples(path):
    result=[]
    with Path(path).open(newline='',encoding='utf-8-sig') as handle:
        reader=csv.DictReader(handle)
        fields=('time_s','voltage_v','current_a','temperature_c')
        if not set(fields).issubset(reader.fieldnames or []):
            raise ValueError('CSV requires: time_s,voltage_v,current_a,temperature_c; optional cycle_id')
        for line,row in enumerate(reader,2):
            try:
                result.append(Sample(*(float(row[f]) for f in fields),cycle_id=(row.get('cycle_id') or 'cycle-1').strip()))
            except (ValueError,TypeError,KeyError) as exc:
                raise ValueError(f'Invalid numeric data at CSV row {line}') from exc
    validate_samples(result)
    return result


def split_interval(left,right):
    """Integrate positive/negative current separately; never cancel across zero.

    Current and voltage are linearly interpolated at a current zero crossing.
    Ah and endpoint power are then trapezoid-integrated on each subinterval.
    Energy is an approximation for varying voltage * current, as documented.
    """
    if right.time_s<=left.time_s: raise ValueError('Interval duration must be positive')
    if left.cycle_id!=right.cycle_id: return []
    cuts=[0.0,1.0]
    if left.current_a*right.current_a<0:
        cuts.insert(1,-left.current_a/(right.current_a-left.current_a))
    parts=[]
    for start,end in zip(cuts,cuts[1:]):
        dt=(right.time_s-left.time_s)*(end-start)
        i0=left.current_a+(right.current_a-left.current_a)*start
        i1=left.current_a+(right.current_a-left.current_a)*end
        v0=left.voltage_v+(right.voltage_v-left.voltage_v)*start
        v1=left.voltage_v+(right.voltage_v-left.voltage_v)*end
        avg_i=(i0+i1)/2
        mode='charge' if avg_i>0 else 'discharge' if avg_i<0 else 'rest'
        ah=abs(avg_i)*dt/3600
        wh=abs((v0*i0+v1*i1)/2)*dt/3600
        parts.append(dict(cycle_id=left.cycle_id,mode=mode,
                          start_s=left.time_s+(right.time_s-left.time_s)*start,
                          end_s=left.time_s+(right.time_s-left.time_s)*end,
                          duration_s=dt,capacity_ah=ah,energy_wh=wh))
    return parts


def analyze(samples,matched_cycle=False,max_gap_s=None):
    validate_samples(samples)
    if max_gap_s is not None and (not math.isfinite(max_gap_s) or max_gap_s<=0):
        raise ValueError('max_gap_s must be positive')
    totals={key:0.0 for key in ('charge_ah','discharge_ah','charge_wh','discharge_wh','integrated_duration_s')}
    cycles={}
    segments=[]
    skipped_boundaries=0
    skipped_gaps=0
    max_observed_gap=0.0
    for left,right in zip(samples,samples[1:]):
        dt=right.time_s-left.time_s
        max_observed_gap=max(max_observed_gap,dt)
        if left.cycle_id!=right.cycle_id:
            skipped_boundaries+=1
            continue
        if max_gap_s is not None and dt>max_gap_s:
            skipped_gaps+=1
            continue
        for part in split_interval(left,right):
            cyc=cycles.setdefault(part['cycle_id'],{key:0.0 for key in totals})
            for obj in (totals,cyc):
                obj['integrated_duration_s']+=part['duration_s']
                if part['mode']!='rest':
                    obj[part['mode']+'_ah']+=part['capacity_ah']
                    obj[part['mode']+'_wh']+=part['energy_wh']
            if segments and segments[-1]['cycle_id']==part['cycle_id'] and segments[-1]['mode']==part['mode'] and abs(segments[-1]['end_s']-part['start_s'])<1e-9:
                segments[-1]['end_s']=part['end_s']
                for key in ('duration_s','capacity_ah','energy_wh'): segments[-1][key]+=part[key]
            else: segments.append(part.copy())
    def add_ratio(obj):
        has_both=obj['charge_wh']>0 and obj['discharge_wh']>0
        obj['observed_discharge_charge_energy_ratio_pct']=100*obj['discharge_wh']/obj['charge_wh'] if has_both else None
        obj['round_trip_efficiency_pct']=obj['observed_discharge_charge_energy_ratio_pct'] if matched_cycle and has_both and not skipped_gaps and not skipped_boundaries else None
    add_ratio(totals)
    for c in cycles.values(): add_ratio(c)
    return dict(schema_version=1,current_sign='positive=charge, negative=discharge',sample_count=len(samples),
                matched_cycle_asserted_by_user=matched_cycle,
                max_gap_filter_s=max_gap_s,max_observed_gap_s=max_observed_gap,
                skipped_cycle_boundary_intervals=skipped_boundaries,skipped_large_gap_intervals=skipped_gaps,
                total_elapsed_s=samples[-1].time_s-samples[0].time_s,
                temperature_min_c=min(x.temperature_c for x in samples),temperature_max_c=max(x.temperature_c for x in samples),
                voltage_min_v=min(x.voltage_v for x in samples),voltage_max_v=max(x.voltage_v for x in samples),
                totals=totals,cycles=cycles,segments=segments)


def demo_samples():
    samples=[]
    for t in range(0,3601,60):
        f=t/3600
        samples.append(Sample(t,12+2.4*f,0 if t in (0,3600) else 2,25+5*math.sin(math.pi*f/2),'demo-001'))
    for t in range(3660,4201,60):
        f=(t-3600)/600
        samples.append(Sample(t,14.4-.8*f,0,30-2*f,'demo-001'))
    for t in range(4320,11401,120):
        f=(t-4200)/7200
        samples.append(Sample(t,13.6-2.2*f,0 if t==11400 else -1,28+3*math.sin(math.pi*f),'demo-001'))
    return samples


def write_samples(path,samples):
    with Path(path).open('w',encoding='utf-8-sig',newline='') as handle:
        writer=csv.DictWriter(handle,fieldnames=list(asdict(samples[0])))
        writer.writeheader();writer.writerows(asdict(s) for s in samples)


def make_report(result,samples,data_kind):
    total=result['totals']
    ratio=total['observed_discharge_charge_energy_ratio_pct']
    efficiency=total['round_trip_efficiency_pct']
    scope='합성 시연 데이터 · 실제 배터리 측정 결과가 아닙니다.' if data_kind=='synthetic_demo' else '사용자 CSV 분석 · 시험 장비 및 원본 데이터의 교정·출처는 사용자가 확인해야 합니다.'
    content='<div class="callout"><strong>'+scope+'</strong><br>전류 부호: 양수는 충전, 음수는 방전. 부호가 바뀌는 구간은 0 A 교차점에서 분리하여 계산합니다.</div>'
    content+=cards([('Charge',f'{total["charge_ah"]:.4f} Ah',f'{total["charge_wh"]:.4f} Wh'),('Discharge',f'{total["discharge_ah"]:.4f} Ah',f'{total["discharge_wh"]:.4f} Wh'),('Observed energy ratio',f'{ratio:.2f}%' if ratio is not None else 'N/A','not automatically a round-trip efficiency'),('Peak temperature',f'{result["temperature_max_c"]:.2f} °C',f'{result["sample_count"]} input samples')])
    if efficiency is None:
        content+='<p class="callout warning">왕복효율은 산출하지 않았습니다. 동일 시스템 경계·동등한 초기/종료 SOC·완전한 시험 구간을 확인한 경우에만 <code>--matched-cycle</code>을 사용하십시오. 관측 에너지 비는 구간 선택에 따라 100%를 넘을 수 있습니다.</p>'
    else:
        content+=f'<p class="callout">User-asserted matched-cycle energy efficiency: <strong>{efficiency:.2f}%</strong>. 동일 SOC 등 시험 경계 조건은 프로그램이 원본 CSV만으로 검증하지 않습니다.</p>'
    content+=chart([('Voltage',[(s.time_s/3600,s.voltage_v) for s in samples])],'Voltage profile','Time (h)','Voltage (V)')
    content+=chart([('Current (+ charge)',[(s.time_s/3600,s.current_a) for s in samples])],'Charge / discharge current','Time (h)','Current (A)')
    content+=chart([('Temperature',[(s.time_s/3600,s.temperature_c) for s in samples])],'Thermal observation','Time (h)','Temperature (°C)')
    content+='<section class="panel"><h2>Cycle aggregates</h2>'+table(['Cycle','Charge Ah','Discharge Ah','Charge Wh','Discharge Wh','Observed ratio %'],[(cycle,f'{v["charge_ah"]:.5f}',f'{v["discharge_ah"]:.5f}',f'{v["charge_wh"]:.5f}',f'{v["discharge_wh"]:.5f}',f'{v["observed_discharge_charge_energy_ratio_pct"]:.2f}' if v['observed_discharge_charge_energy_ratio_pct'] is not None else 'N/A') for cycle,v in result['cycles'].items()])+'</section>'
    content+='<section class="panel"><h2>Operating segments (first 40)</h2>'+table(['Cycle','Mode','Start s','End s','Duration s','Ah','Wh'],[(v['cycle_id'],v['mode'],f'{v["start_s"]:.2f}',f'{v["end_s"]:.2f}',f'{v["duration_s"]:.2f}',f'{v["capacity_ah"]:.5f}',f'{v["energy_wh"]:.5f}') for v in result['segments'][:40]])+'<p class="note">전체 구간은 segments.csv에 저장됩니다.</p></section>'
    content+='<section class="panel"><h2>Data completeness and integration</h2>'+table(['Metric','Result'],[('Elapsed time',f'{result["total_elapsed_s"]:.2f} s'),('Integrated time',f'{total["integrated_duration_s"]:.2f} s'),('Maximum observed sample gap',f'{result["max_observed_gap_s"]:.2f} s'),('Skipped cycle-ID boundary intervals',result['skipped_cycle_boundary_intervals']),('Skipped large-gap intervals',result['skipped_large_gap_intervals'])])+'<p>각 적분 구간의 Ah는 평균 전류 × 시간, Wh는 양 끝점 전력의 평균 × 시간으로 계산합니다. 변화가 빠르면 샘플 주기를 줄여야 합니다. 전류 0 A 교차 시 전압을 선형 보간한 후 양·음 영역을 따로 적분합니다.</p></section>'
    return page('Battery Test Analyzer','충방전 CSV를 용량·에너지·온도·운전 구간 보고서로 바꾸는 재현 가능한 분석 도구.',content)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--demo',action='store_true')
    parser.add_argument('--input',type=Path,help='CSV path; see data/sample_cycle.csv')
    parser.add_argument('--output',type=Path,default=Path('output'))
    parser.add_argument('--matched-cycle',action='store_true',help='Assert equal start/end SOC, matched system boundaries and complete cycles; required for the efficiency label')
    parser.add_argument('--max-gap-s',type=float,help='Skip integration over sampling gaps longer than this limit')
    args=parser.parse_args()
    if args.demo and args.input: parser.error('Choose --demo or --input, not both')
    try:
        samples=read_samples(args.input) if args.input else demo_samples()
        result=analyze(samples,args.matched_cycle,args.max_gap_s)
        result['data_kind']='user_csv' if args.input else 'synthetic_demo'
        result['source_name']=args.input.name if args.input else 'built-in deterministic synthetic cycle'
        args.output.mkdir(parents=True,exist_ok=True)
        write_samples(args.output/'input_trace.csv',samples)
        (args.output/'summary.json').write_text(json.dumps(result,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf-8')
        with (args.output/'segments.csv').open('w',encoding='utf-8-sig',newline='') as handle:
            writer=csv.DictWriter(handle,fieldnames=['cycle_id','mode','start_s','end_s','duration_s','capacity_ah','energy_wh'])
            writer.writeheader();writer.writerows(result['segments'])
        (args.output/'report.html').write_text(make_report(result,samples,result['data_kind']),encoding='utf-8')
        print(f'Samples: {len(samples)} | charge={result["totals"]["charge_ah"]:.6f} Ah | discharge={result["totals"]["discharge_ah"]:.6f} Ah')
        print(f'Report: {(args.output/"report.html").resolve()}')
        return 0
    except (ValueError,TypeError,OSError) as exc: parser.error(str(exc))


if __name__=='__main__': raise SystemExit(main())
