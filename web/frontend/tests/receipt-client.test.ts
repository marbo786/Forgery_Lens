import { describe, expect, it } from 'vitest';
import samples from '@/data/sample-results.json';
import { parseResult, savedAnalysis, validateFile, type Sample } from '@/lib/receipt-client';

const analyzed = () => structuredClone(samples.edited.result) as Record<string, unknown>;

describe('saved specimen results', () => {
  it.each(['original', 'edited', 'blurred'] satisfies Sample[])('%s replays a valid analysis', sample => {
    const result = savedAnalysis(sample);
    expect(result.outcome).toBe('analyzed');
    expect(result.tiles?.length).toBeGreaterThan(1);
    const best = result.tiles!.reduce((top, tile) => tile.logit > top.logit ? tile : top);
    expect({ x: best.x, y: best.y, width: best.width, height: best.height }).toEqual(result.top_tile);
  });
});

describe('parseResult', () => {
  it('accepts a typed unsupported-input result', () => {
    const value = { outcome: 'unsupported_input', reason: 'animated', advice: 'Choose a single-frame image.' };
    expect(parseResult(value)).toEqual(value);
  });

  it.each([
    ['an unknown decision', { decision: 'approve' }],
    ['a probability above one', { calibrated_probability: 1.5 }],
    ['a non-finite time', { inference_ms: Number.NaN }],
    ['a tile outside the image', { top_tile: { x: .9, y: 0, width: .2, height: .1 } }],
    ['a zero-width tile', { top_tile: { x: .1, y: 0, width: 0, height: .1 } }],
    ['a tile without a logit', { tiles: [{ x: 0, y: 0, width: .5, height: .5 }] }],
    ['missing advice', { advice: undefined }],
  ])('rejects %s', (_, change) => {
    expect(() => parseResult({ ...analyzed(), ...change })).toThrow('unreadable');
  });

  it('rejects an unknown unsupported-input reason', () => {
    expect(() => parseResult({ outcome: 'unsupported_input', reason: 'virus', advice: 'x' })).toThrow();
  });
});

describe('validateFile', () => {
  it('rejects empty files', async () => {
    expect(await validateFile(new File([], 'receipt.png', { type: 'image/png' })))
      .toMatchObject({ outcome: 'unsupported_input', reason: 'empty' });
  });

  it('rejects formats other than JPEG, PNG and WebP, including by extension', async () => {
    expect(await validateFile(new File(['%PDF'], 'claim.pdf', { type: 'application/pdf' })))
      .toMatchObject({ reason: 'unsupported_format' });
    expect(await validateFile(new File(['GIF89a'], 'receipt.gif')))
      .toMatchObject({ reason: 'unsupported_format' });
  });

  it('rejects files over 8 MiB before decoding them', async () => {
    const large = new File([new Uint8Array(8 * 1024 * 1024 + 1)], 'receipt.jpg');
    expect(await validateFile(large)).toMatchObject({ reason: 'too_large' });
  });
});
