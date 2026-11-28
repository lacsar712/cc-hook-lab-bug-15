const 投递台 = {
  async getJSON(url, opt) {
    const r = await fetch(url, opt);
    if (r.status === 401) { location.href = '/login'; throw new Error('未登录'); }
    const data = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(data.错误 || data.error || r.statusText);
    return data;
  },
  async postJSON(url, body) {
    return this.getJSON(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body || {}),
    });
  },
  安全文本(s) {
    const d = document.createElement('div');
    d.textContent = s == null ? '' : String(s);
    return d.innerHTML;
  },
  徽章(状态) {
    const span = document.createElement('span');
    span.className = '徽章 ' + (状态 || '');
    span.textContent = 状态 || '—';
    return span;
  },
  行(html) {
    const tr = document.createElement('tr');
    tr.innerHTML = html;
    return tr;
  },
  空态(msg) { return msg || '暂无数据'; },
  async 刷齐套灯() {
    const chip = document.getElementById('rqclr-chip');
    if (!chip) return null;
    try {
      const b = await this.getJSON('/api/rqclr/看板');
      chip.textContent = b.panel_chip + (b.aligned ? ' · 对齐' : ' · 未对齐');
      chip.dataset.aligned = b.aligned ? '1' : '0';
      chip.dataset.emptySuccess = String(b.empty_success ?? 0);
      chip.dataset.payloadMismatch = String(b.payload_mismatch ?? 0);
      return b;
    } catch (e) {
      chip.textContent = '灯未知';
      chip.dataset.aligned = '0';
      return null;
    }
  },
};

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', () => 投递台.刷齐套灯());
} else {
  投递台.刷齐套灯();
}
