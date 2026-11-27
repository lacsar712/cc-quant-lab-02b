import { api } from "../api.js";
import { drawEquityLine, fmtNum } from "../chart.js";

export const BacktestPanel = {
  name: "BacktestPanel",
  props: { symbolId: Number, strategyId: Number, strategyVer: Number },
  emits: ["toast", "refresh"],
  data() {
    return {
      batches: [],
      equity: [],
      capital: 1000000,
      loading: false,
      selectedBatch: null,
      selectedBatchInfo: null,
    };
  },
  async mounted() {
    await this.reload();
  },
  template: `
  <section>
    <h2>回测批</h2>
    <div class="sim-bar">
      <label>起始资金<input class="num" type="number" v-model.number="capital" /></label>
      <span v-if="strategyVer" class="num">当前策略版次 v{{ strategyVer }}</span>
      <button :disabled="loading || !symbolId || !strategyId" @click="run">运行回测批</button>
      <span v-if="!symbolId || !strategyId">请先在研究台选择品种与策略</span>
    </div>
    <table class="data-table" style="margin-top:0.75rem">
      <thead>
        <tr><th>批次号</th><th>策略</th><th>品种</th><th>版次</th><th>参数指纹</th><th>状态</th><th>起始</th><th>结束</th><th>胜率</th><th>回撤</th><th></th></tr>
      </thead>
      <tbody>
        <tr v-for="b in batches" :key="b.id">
          <td class="num">{{ b.批次号 }}</td>
          <td>{{ b.策略名 }}</td>
          <td>{{ b.品种代码 }}</td>
          <td class="num">v{{ b.版次 || "—" }}</td>
          <td class="num">{{ shortFp(b.参数指纹) }}</td>
          <td :title="b.拒因 || ''" :class="{ 'alert-warn': b.状态 === '已拒绝' }">{{ b.状态 }}</td>
          <td class="num">{{ fmt(b.起始资金) }}</td>
          <td class="num">{{ fmt(b.结束资金) }}</td>
          <td class="num">{{ pct(b.胜率) }}</td>
          <td class="num">{{ pct(b.最大回撤) }}</td>
          <td><button v-if="b.状态 !== '已拒绝'" @click="loadCurve(b.id)">曲线</button></td>
        </tr>
      </tbody>
    </table>
    <p v-if="selectedBatchInfo" class="num">
      批详情 {{ selectedBatchInfo.批次号 }} · 版次 v{{ selectedBatchInfo.版次 || "—" }}
      · 参数指纹 {{ selectedBatchInfo.参数指纹 || "—" }}
      <span v-if="selectedBatchInfo.拒因" class="alert-warn">· 拒因：{{ selectedBatchInfo.拒因 }}</span>
    </p>
    <div class="chart-box" ref="eqBox" style="min-height:220px;margin-top:0.75rem"></div>
  </section>
  `,
  methods: {
    fmt: fmtNum,
    pct(v) {
      if (v === null || v === undefined) return "—";
      return (Number(v) * 100).toFixed(2) + "%";
    },
    shortFp(fp) {
      return fp ? String(fp).slice(0, 8) : "—";
    },
    async reload() {
      const data = await api.backtestBatches();
      this.batches = data.items || [];
    },
    async run() {
      this.loading = true;
      try {
        const res = await api.runBacktest({
          strategy_id: this.strategyId,
          symbol_id: this.symbolId,
          capital: this.capital,
          版次: this.strategyVer,
        });
        this.$emit("toast", `批次 ${res.batch_code} 完成（v${res.版次}），终值 ${fmtNum(res.end_capital)}`);
        await this.reload();
        await this.loadCurve(res.batch_id);
      } catch (e) {
        this.$emit("toast", e.message);
        this.$emit("refresh");
        await this.reload();
      } finally {
        this.loading = false;
      }
    },
    async loadCurve(id) {
      this.selectedBatch = id;
      const data = await api.batchEquity(id);
      this.equity = data.points || [];
      this.selectedBatchInfo = data.batch || null;
      drawEquityLine(this.$refs.eqBox, this.equity, 720, 220);
    },
  },
};
