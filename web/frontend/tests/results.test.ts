import { describe, expect, it } from 'vitest';
import results from '@/data/results.json';
import { limitRows, stressConditions, type ResultsData } from '@/lib/results';

const data = results as ResultsData;

describe('study targets', () => {
  it('formats every target and judges it in the right direction', () => {
    const rows = limitRows(data.limits);
    expect(rows).toHaveLength(Object.keys(data.limits).length);
    expect(rows.find(row => row.label === 'WildReceipt priority recall')).toEqual(
      { label: 'WildReceipt priority recall', observed: '0%', target: '≥ 90%', outcome: 'Missed' });
    expect(rows.find(row => row.label === 'Model parameters')).toMatchObject({ observed: '927,585', outcome: 'Met' });
    expect(rows.find(row => row.label === 'Development accepted error')).toMatchObject({ observed: 'Undefined', outcome: 'N/A' });
  });
});

describe('published results', () => {
  it('labels every stress condition', () => {
    for (const row of data.stress) expect(stressConditions[row.id]).toBeTruthy();
  });

  it('pairs TruFor with the published residual-42 AUROCs', () => {
    const published = Object.fromEntries(data.cohorts.map(cohort => [cohort.name, cohort.auroc]));
    for (const row of data.external_baseline) {
      expect(row.trufor - row.delta).toBeCloseTo(row.residual, 3);
      if (row.name in published) expect(row.residual).toBe(published[row.name]);
      expect(row.trufor_interval[0]).toBeLessThanOrEqual(row.trufor);
      expect(row.trufor).toBeLessThanOrEqual(row.trufor_interval[1]);
    }
  });

  it('pairs the dense follow-up with the same residual-42 AUROCs', () => {
    const baseline = Object.fromEntries(data.external_baseline.map(row => [row.name, row.residual]));
    expect(data.follow_up.map(row => row.name)).toEqual(data.external_baseline.map(row => row.name));
    for (const row of data.follow_up) {
      expect(row.dense_seed42 - row.delta).toBeCloseTo(row.residual, 3);
      expect(row.residual).toBe(baseline[row.name]);
      expect(row.delta_interval[0]).toBeLessThanOrEqual(row.delta);
      expect(row.delta).toBeLessThanOrEqual(row.delta_interval[1]);
    }
  });
});
