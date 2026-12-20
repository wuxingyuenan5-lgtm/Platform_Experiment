export function analysisContext(value: unknown) {
  const json = JSON.stringify(value);
  if (!json || json.length > 48000) throw new Error('本次底稿过长，请缩小分析范围后再试。');
  return json;
}

export async function readAnalysisStream(
  stream: ReadableStream<Uint8Array>,
  onDelta: (value: string) => void,
) {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let pending = '';
  let receivedText = false;
  let completed = false;
  function receive(line: string) {
    if (!line.trim()) return;
    let event;
    try {
      event = JSON.parse(line);
    } catch {
      throw new Error('模型响应格式异常，请重新生成。');
    }
    if (completed) throw new Error('模型响应结束后仍有数据，请重新生成。');
    if (event?.type === 'error') throw new Error(event.message || 'AI 服务返回错误');
    if (event?.type === 'done') {
      if (!receivedText) throw new Error('模型未返回分析内容。');
      completed = true;
    } else if (event?.type === 'delta' && typeof event.text === 'string') {
      if (event.text.trim()) receivedText = true;
      onDelta(event.text);
    } else throw new Error('模型响应格式异常，请重新生成。');
  }
  try {
    for (;;) {
      const { done, value } = await reader.read();
      pending += decoder.decode(value, { stream: !done });
      const lines = pending.split('\n');
      pending = lines.pop() || '';
      lines.forEach(receive);
      if (done) break;
    }
    receive(pending);
    if (!completed) throw new Error('连接提前结束，未收到完整分析。');
  } finally {
    reader.releaseLock();
  }
}
