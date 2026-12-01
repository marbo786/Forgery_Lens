'use client';

import Image from 'next/image';
import { CircleHelp, FileImage, ListChecks, ScanLine, TriangleAlert, UploadCloud } from 'lucide-react';
import { useEffect, useId, useRef, useState } from 'react';
import original from '../../specimens/original.png';
import edited from '../../specimens/edited.png';
import blurred from '../../specimens/blurred.png';
import originalThumb from './assets/original-thumb.webp';
import editedThumb from './assets/edited-thumb.webp';
import blurredThumb from './assets/blurred-thumb.webp';
import { Button } from '@/components/ui/button';
import { ReceiptViewer } from '@/components/receipt-viewer';
import savedSamples from '@/data/sample-results.json';
import { decisionLabels, percent, replay, validateFile, type Analysis, type ReceiptResult, type Sample } from '@/lib/receipt-client';

// The document score is the single highest-scoring tile. When that tile lies outside the edit,
// the edited and original samples record the same score, which reads as a bug without context.
const sameSavedScore = savedSamples.edited.result.calibrated_probability === savedSamples.original.result.calibrated_probability;
const sameScoreNote = 'Edited and original share this score. The document score comes from the single highest-scoring ' +
  'tile, which lies outside the edit in both images. Tiles over the edit did change, but none outscored it.';

const samples = { edited: { image: edited, thumbnail: editedThumb, name: 'Edited' },
  original: { image: original, thumbnail: originalThumb, name: 'Original' },
  blurred: { image: blurred, thumbnail: blurredThumb, name: 'Blurred' } } as const;
type Selection = { kind: 'sample'; sample: Sample } | { kind: 'file'; file: File; type: string; url: string };
type State = { status: 'idle' | 'validating' | 'working' } |
  { status: 'ready'; result: ReceiptResult } | { status: 'failed'; message: string };

function Findings({ result, note }: { result: Analysis; note?: string }) {
  const Icon = result.decision === 'inconclusive' ? CircleHelp : result.decision === 'prioritize_review' ? TriangleAlert : ListChecks;
  const probability = percent(result.calibrated_probability);
  return (
    <div className="findings">
      <p className="finding-source">Saved model output</p>
      <div className="decision" data-decision={result.decision}><Icon size={18} aria-hidden="true"/> {decisionLabels[result.decision]}</div>
      <div className="probability" role="meter" aria-label="Estimated edit probability" aria-valuemin={0}
        aria-valuemax={100} aria-valuenow={result.calibrated_probability * 100} aria-valuetext={probability}>
        <div className="dial" aria-hidden="true">
          <svg viewBox="0 0 152 82"><path d="M 8 76 A 68 68 0 0 1 144 76" className="dial-base" pathLength={1} />
            <path d="M 8 76 A 68 68 0 0 1 144 76" className="dial-value" pathLength={1}
              style={{ strokeDasharray: result.calibrated_probability + ' 1' }} /></svg>
          <strong>{probability}</strong>
        </div>
        <span>Estimated edit probability</span>
      </div>
      <div className="confidence">
        <label>Binary prediction confidence <strong>{percent(result.confidence)}</strong>
          <meter min={0} max={1} value={result.confidence} /></label>
      </div>
      <p>{result.advice}</p>
      {note && <p className="finding-note">{note}</p>}
      <dl className="timing"><dt>Recorded analysis time</dt>
        <dd>{result.inference_ms.toFixed(2)} ms</dd></dl>
    </div>
  );
}

export default function Demo() {
  const inputId = useId();
  const [selection, setSelection] = useState<Selection | null>(null);
  const [state, setState] = useState<State>({ status: 'idle' });
  const [dragging, setDragging] = useState(false);
  const [version, setVersion] = useState(0);
  const controller = useRef<AbortController | null>(null);
  const uploadUrl = useRef<string | null>(null);
  const validation = useRef(0);
  const fileInput = useRef<HTMLInputElement>(null);
  const dragDepth = useRef(0);

  function cancel() {
    controller.current?.abort();
    validation.current++;
  }

  function clearUpload() {
    if (uploadUrl.current) URL.revokeObjectURL(uploadUrl.current);
    uploadUrl.current = null;
  }

  useEffect(() => () => {
    controller.current?.abort();
    if (uploadUrl.current) URL.revokeObjectURL(uploadUrl.current);
    validation.current++;
  }, []);

  async function run(sample: Sample) {
    cancel();
    const task = new AbortController();
    controller.current = task;
    setState({ status: 'working' });
    try {
      const result = await replay(sample, task.signal);
      if (!task.signal.aborted) setState({ status: 'ready', result });
    } catch (error) {
      if (!task.signal.aborted) setState({ status: 'failed',
        message: error instanceof Error ? error.message : 'The saved output could not be loaded. Try again.' });
    }
  }

  async function takeFile(file: File) {
    cancel();
    clearUpload();
    setSelection(null);
    const generation = validation.current;
    setState({ status: 'validating' });
    const checked = await validateFile(file);
    if (generation !== validation.current) return;
    if ('outcome' in checked) {
      setState({ status: 'ready', result: checked });
      return;
    }
    const url = URL.createObjectURL(file);
    uploadUrl.current = url;
    setSelection({ kind: 'file', file, type: checked.type, url });
    setVersion(old => old + 1);
    setState({ status: 'idle' });
  }

  function takeSample(sample: Sample) {
    clearUpload();
    setSelection({ kind: 'sample', sample });
    setVersion(old => old + 1);
    void run(sample);
  }

  const working = state.status === 'working';
  const result = state.status === 'ready' && state.result.outcome === 'analyzed' ? state.result : undefined;
  const preview = selection?.kind === 'sample'
    ? { src: samples[selection.sample].image.src, name: samples[selection.sample].name + ' fictional receipt' }
    : selection?.kind === 'file' ? { src: selection.url, name: 'Selected receipt image' } : null;

  const surfaceState = dragging ? 'drag' : state.status === 'working' ? 'processing'
    : state.status === 'ready' ? (result ? 'result' : 'unsupported') : state.status;

  return (
    <div className="demo-body">
      <div className="demo-tools">
        <p>Fictional samples replay recorded model outputs. Your own image is only previewed and never leaves this tab.</p>
      </div>
      <div className="desk demo-desk">
        <div className="viewer">
          <div className="viewer-bar"><span><FileImage size={16} aria-hidden="true" /> Receipt preview</span>
            {preview && <button type="button" className="text-button" onClick={() => fileInput.current?.click()}>Choose another file</button>}
          </div>
          <input ref={fileInput} id={inputId} type="file" className="sr-only-file" tabIndex={-1}
            aria-label="Choose a receipt image" accept="image/jpeg,image/png,image/webp"
            onChange={(event) => { const file = event.currentTarget.files?.[0]; event.currentTarget.value = ''; if (file) void takeFile(file); }} />
          <div className="studio-surface" data-state={surfaceState} onDragEnter={(event) => { event.preventDefault(); dragDepth.current++; setDragging(true); }}
            onDragOver={(event) => event.preventDefault()} onDragLeave={(event) => { event.preventDefault(); if (--dragDepth.current <= 0) setDragging(false); }}
            onDrop={(event) => { event.preventDefault(); dragDepth.current = 0; setDragging(false);
              const file = event.dataTransfer.files[0]; if (file) void takeFile(file); }}>
            {dragging && <div className="drag-prompt">Drop to preview this receipt</div>}
            {preview
              ? <ReceiptViewer key={version} {...preview} result={result} showEdit={selection?.kind === 'sample' && selection.sample === 'edited'} />
              : <button type="button" className="dropzone" data-dragging={dragging}
                  onClick={() => fileInput.current?.click()}>
                  <span className="drop-icon"><UploadCloud size={30} strokeWidth={1.4} aria-hidden="true" /></span>
                  <strong>{state.status === 'validating' ? 'Checking the image' : 'Drop a receipt here'}</strong><span>or choose a file</span>
                  <small>JPEG, PNG, WebP · up to 8 MiB</small>
                </button>}
          </div>
        </div>
        <aside className="inspector demo-inspector" aria-label="Receipt findings">
          <div>
            <h3>Try a fictional receipt</h3>
            <div className="specimens demo-specimens" role="group" aria-label="Choose a fictional receipt">
              {(Object.keys(samples) as Sample[]).map(id => <button type="button" className="specimen" key={id}
                aria-pressed={selection?.kind === 'sample' && selection.sample === id} onClick={() => takeSample(id)}>
                <Image src={samples[id].thumbnail} alt="" width={30} height={43} />{samples[id].name}
              </button>)}
            </div>
          </div>
          <div className="result-slot" aria-live="polite">
            {state.status === 'validating' && <p>Checking the image…</p>}
            {working && <div className="processing-panel" role="status">
              <ScanLine size={23} aria-hidden="true" />
              <p>Loading saved model output.</p>
              <Button type="button" variant="outline" onClick={() => { cancel(); setState({ status: 'idle' }); }}>Cancel</Button>
            </div>}
            {state.status === 'failed' && <div className="outcome-message">
              <h3>Analysis unavailable</h3><p>{state.message}</p>
              {selection?.kind === 'sample' && <Button type="button" onClick={() => run(selection.sample)}>Retry</Button>}
            </div>}
            {state.status === 'ready' && state.result.outcome === 'unsupported_input' &&
              <div className="outcome-message" data-state="unsupported"><h3>Unsupported input</h3><p>{state.result.advice}</p></div>}
            {result && <Findings result={result}
              note={sameSavedScore && selection?.kind === 'sample' && selection.sample !== 'blurred'
                ? sameScoreNote : undefined} />}
            {state.status === 'idle' && (selection
              ? <p>Preview only. The model does not run in the browser; choose a fictional sample to see saved analysis.</p>
              : <p>Choose a sample or add an image to start.</p>)}
          </div>
        </aside>
      </div>
    </div>
  );
}
