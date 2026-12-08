import {
  Area, AreaChart, Bar, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from 'recharts'
import { CloudRain, History } from 'lucide-react'

const tooltipStyle = { background: 'var(--surface)', border: '1px solid var(--border)', borderRadius: 12 }

export function ClimateChart({ climate, i18n }) {
  const { t, number, month } = i18n
  const data = climate.monthly.map((row) => ({ ...row, label: month(row.month) }))
  return (
    <section className="surface chart-card" data-pdf-break>
      <header className="section-heading">
        <span className="tile-icon"><CloudRain size={20} aria-hidden="true" /></span>
        <div><h3>{t('climate')}</h3>
          {climate.start_year && <p>{t('climatePeriod')} · {climate.start_year}–{climate.end_year}</p>}
        </div>
      </header>
      {!data.length ? <p className="muted">{t('climateEmpty')}</p> : <>
        <div className="chart-legend">
          <span><i className="rain-color" />{t('monthlyRain')} · mm</span>
          <span><i className="temp-color" />{t('monthlyTemp')} · °C</span>
        </div>
        <div className="chart" role="img" aria-label={t('climate')}>
          <ResponsiveContainer width="100%" height="100%">
            <ComposedChart data={data} margin={{ top: 10, right: 2, left: 0, bottom: 0 }}>
              <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 5" />
              <XAxis dataKey="label" tickLine={false} axisLine={false} minTickGap={12} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
              <YAxis yAxisId="rain" width={35} tickLine={false} axisLine={false}
                tick={{ fill: 'var(--muted)', fontSize: 11 }} />
              <YAxis yAxisId="temp" width={29} orientation="right" tickLine={false} axisLine={false}
                tick={{ fill: 'var(--muted)', fontSize: 11 }} />
              <Tooltip contentStyle={tooltipStyle} formatter={(value, name) => [`${number(value)} ${name === t('monthlyRain') ? 'mm' : '°C'}`, name]} />
              <Bar dataKey="rainfall" name={t('monthlyRain')} yAxisId="rain" radius={[5, 5, 0, 0]} fill="var(--rain)" maxBarSize={24} isAnimationActive={false} />
              <Line dataKey="temperature" name={t('monthlyTemp')} yAxisId="temp" type="monotone" stroke="var(--temperature)"
                strokeWidth={2.5} dot={false} isAnimationActive={false} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </>}
    </section>
  )
}

export function TrendChart({ prediction, i18n }) {
  const { t, number } = i18n
  const data = prediction.trend
  return (
    <section className="surface chart-card" data-pdf-break>
      <header className="section-heading">
        <span className="tile-icon"><History size={20} aria-hidden="true" /></span>
        <div><h3>{t('history')}</h3><p>{t('historyContext')}</p></div>
      </header>
      {!data.length ? <p className="muted">{t('noDistrictHistory')}</p> : (
        <div className="chart" role="img" aria-label={t('history')}>
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 12, right: 18, left: 0, bottom: 4 }}>
              <defs><linearGradient id="trend-fill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="5%" stopColor="var(--rain)" stopOpacity={0.38} />
                <stop offset="100%" stopColor="var(--rain)" stopOpacity={0.03} />
              </linearGradient></defs>
              <CartesianGrid vertical={false} stroke="var(--border)" strokeDasharray="3 5" />
              <XAxis dataKey="year" type="number" domain={['dataMin', 'dataMax']} allowDecimals={false} minTickGap={14}
                tickLine={false} axisLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
              <YAxis width={36} tickLine={false} axisLine={false} tick={{ fill: 'var(--muted)', fontSize: 11 }} />
              <Tooltip contentStyle={tooltipStyle} formatter={(value) => [`${number(value, 2)} t/ha`, t('observedYield')]}/>
              <Area type="linear" dataKey="yield_t_ha" stroke="var(--chart-line)" strokeWidth={2.7}
                fill="url(#trend-fill)" dot={{ r: 3, strokeWidth: 1 }} isAnimationActive={false} />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  )
}
