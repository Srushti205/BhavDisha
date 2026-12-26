/**
 * Temporary self-contained mock data & live calculation engine
 * for BhavDisha (भावदिशा) — PICT TechFiesta'27 AG-05 Round 1.
 *
 * Verified reference formula:
 *   Cash = Q * (1 - s) * P * (1 - c) - Q * (h + w) - T
 *
 * Default Dindori 10 qtl Red Onion:
 *   s = 1.96% (0.0196) -> saleableQty = 9.804 qtl
 *   h + w = ₹5.80 / dispatched qtl -> ₹58.00
 *   T = 2 * km * ₹20/km (round-trip full pickup rent)
 *   - Pimpalgaon (23 km, ₹2,180, T=₹920): ₹20,395
 *   - Lasalgaon  (56 km, ₹2,400, T=₹2,240):
 *       0% fee -> ₹21,232 (+₹837 over Pimpalgaon)
 *       4% fee -> ₹20,290 (Pimpalgaon leads by ₹104 <= ₹500 -> Almost Same — Stay Near)
 *   - Yeola      (89 km, ₹2,420, T=₹3,560): ₹20,108 (Rate needed to match: ₹2,535/qtl)
 *   - Pune (Local, ₹2,600): Skipped at Gate 1 (Different Type — Skipped)
 *   - Load Needed to Profit (Pimpalgaon vs Lasalgaon crossing point):
 *       0% fee -> 6.1 qtl (exact 6.120)
 *       4% fee -> 10.9 qtl (exact 10.858)
 */

export const DEFAULT_SPOILAGE_PCT = 1.96
export const HAMALI_TOLAI_PER_QTL = 5.8
export const TRUCK_RATE_PER_KM = 20
export const SHARED_TEMPO_PER_KM_PER_QTL = 2 // ₹4/km/qtl round trip -> equals full pickup at 10 qtl
export const PICKUP_CAPACITY_QTL = 10
export const CLOSE_CALL_THRESHOLD = 500
export const LASALGAON_ADAT_RATE = 0.04
export const DEFAULT_DATE = '2026-12-17'
export const SUNDAY_DATE = '2026-12-20'

export const DATES = [
  { id: '2026-12-17', label: '17/12/2026', dayEn: 'Thu', dayMr: 'गुरु', isSunday: false },
  { id: '2026-12-20', label: '20/12/2026', dayEn: 'Sun', dayMr: 'रवि', isSunday: true },
]

export const MANDIS = [
  {
    id: 'lasalgaon',
    nameEn: 'Lasalgaon',
    nameMr: 'लासलगाव',
    shortEn: 'Lasalgaon',
    shortMr: 'लासलगाव',
    distanceKm: 56,
    variety: 'Red',
    varietyMr: 'लाल',
    modalPrice: 2400,
    staleModalPrice: 2290,
    v80Spread: 340,
    adatVerified: true,
    sourceEn: 'MSAMB Demo Rate',
    sourceMr: 'MSAMB डेमो भाव',
    freshDate: '16 Dec',
    freshDateMr: '१६ डिसें',
    staleDate: '10 Dec',
    staleDateMr: '१० डिसें',
    rushStatus: 'normal',
    isDistanceEstimated: false,
  },
  {
    id: 'pimpalgaon',
    nameEn: 'Pimpalgaon Baswant',
    nameMr: 'पिंपळगाव बसवंत',
    shortEn: 'Pimpalgaon',
    shortMr: 'पिंपळगाव',
    distanceKm: 23,
    variety: 'Red',
    varietyMr: 'लाल',
    modalPrice: 2180,
    staleModalPrice: 2150,
    v80Spread: 260,
    adatVerified: false,
    sourceEn: 'MSAMB Demo Rate',
    sourceMr: 'MSAMB डेमो भाव',
    freshDate: '16 Dec',
    freshDateMr: '१६ डिसें',
    staleDate: '10 Dec',
    staleDateMr: '१० डिसें',
    rushStatus: 'normal',
    isDistanceEstimated: false,
  },
  {
    id: 'yeola',
    nameEn: 'Yeola',
    nameMr: 'येवला',
    shortEn: 'Yeola',
    shortMr: 'येवला',
    distanceKm: 89,
    variety: 'Red',
    varietyMr: 'लाल',
    modalPrice: 2420,
    staleModalPrice: 2410,
    v80Spread: 380,
    adatVerified: false,
    sourceEn: 'MSAMB Demo Rate',
    sourceMr: 'MSAMB डेमो भाव',
    freshDate: '16 Dec',
    freshDateMr: '१६ डिसें',
    staleDate: '10 Dec',
    staleDateMr: '१० डिसें',
    rushStatus: 'unavailable',
    isDistanceEstimated: false,
  },
  {
    id: 'pune',
    nameEn: 'Pune (Gultekdi)',
    nameMr: 'पुणे (गुलटेकडी)',
    shortEn: 'Pune',
    shortMr: 'पुणे',
    distanceKm: 210, // approx Dindori -> Pune road distance
    variety: 'Local',
    varietyMr: 'लोकल',
    modalPrice: 2600,
    staleModalPrice: 2560,
    v80Spread: 440,
    adatVerified: false,
    sourceEn: 'MSAMB Demo Rate',
    sourceMr: 'MSAMB डेमो भाव',
    freshDate: '16 Dec',
    freshDateMr: '१६ डिसें',
    staleDate: '10 Dec',
    staleDateMr: '१० डिसें',
    rushStatus: 'unavailable',
    isDistanceEstimated: true,
  },
]

export const APMC_CONTACTS = [
  {
    id: 'lasalgaon-apmc',
    type: 'APMC',
    nameEn: 'Lasalgaon APMC',
    nameMr: 'लासलगाव बाजार समिती',
    phone: '02550-266201',
    hoursEn: 'Mon–Sat · 8:30 AM – 4:30 PM',
    hoursMr: 'सोम–शनि · स. ८:३० – सायं. ४:३०',
    noteEn: 'Morning red onion auction starts ~9:30 AM. Closed on Sundays.',
    noteMr: 'लाल कांद्याचा लिलाव सकाळी ~९:३० वाजता सुरू. रविवारी बंद.',
    locationEn: 'Lasalgaon, Tal. Niphad, Nashik',
    locationMr: 'लासलगाव, ता. निफाड, नाशिक',
  },
  {
    id: 'pimpalgaon-apmc',
    type: 'APMC',
    nameEn: 'Pimpalgaon Baswant APMC',
    nameMr: 'पिंपळगाव बसवंत बाजार समिती',
    phone: '02550-250114',
    hoursEn: 'Mon–Sat · 9:00 AM – 5:00 PM',
    hoursMr: 'सोम–शनि · स. ९:०० – सायं. ५:००',
    noteEn: 'Nearest major yard from Dindori (23 km). Best for small loads.',
    noteMr: 'दिंडोरीपासून सर्वात जवळचा मोठा बाजार (२३ किमी). लहान मालासाठी सोयीचा.',
    locationEn: 'Pimpalgaon Baswant, Nashik',
    locationMr: 'पिंपळगाव बसवंत, नाशिक',
  },
  {
    id: 'yeola-apmc',
    type: 'APMC',
    nameEn: 'Yeola APMC',
    nameMr: 'येवला बाजार समिती',
    phone: '02559-265320',
    hoursEn: 'Mon–Sat · 9:00 AM – 4:00 PM',
    hoursMr: 'सोम–शनि · स. ९:०० – दु. ४:००',
    noteEn: 'Farther yard (89 km). Call first to confirm live rate covers rent.',
    noteMr: 'दूरचा बाजार (८९ किमी). भाडे परवडते का ते आधी फोन करून विचारा.',
    locationEn: 'Yeola, Nashik',
    locationMr: 'येवला, नाशिक',
  },
  {
    id: 'pune-apmc',
    type: 'APMC',
    nameEn: 'Pune Gultekdi APMC',
    nameMr: 'पुणे गुलटेकडी बाजार समिती',
    phone: '020-24261490',
    hoursEn: 'Sun–Fri · 6:00 AM – 2:00 PM',
    hoursMr: 'रवि–शुक्र · स. ६:०० – दु. २:००',
    noteEn: 'Board rate is usually Local onion. Confirm Red onion grading first.',
    noteMr: 'इथे बहुतेक लोकल कांद्याचा भाव असतो. लाल कांद्याची प्रत आधी विचारा.',
    locationEn: 'Market Yard, Gultekdi, Pune',
    locationMr: 'मार्केट यार्ड, गुलटेकडी, पुणे',
  },
  {
    id: 'dindori-fpo',
    type: 'FPO',
    nameEn: 'Dindori Krishi FPO',
    nameMr: 'दिंडोरी कृषी उत्पादक संघ',
    phone: '02557-221408',
    hoursEn: 'Daily · 7:30 AM – 6:00 PM',
    hoursMr: 'रोज · स. ७:३० – सायं. ६:००',
    noteEn: 'Helps combine 3–6 qtl lots into a shared pickup to cut rent.',
    noteMr: '३–६ क्विंटल मालासाठी शेअर्ड पिकअपची सोय करून भाडे वाचवतो.',
    locationEn: 'Main Road, Dindori, Nashik',
    locationMr: 'मेन रोड, दिंडोरी, नाशिक',
  },
  {
    id: 'nashik-fpo',
    type: 'FPO',
    nameEn: 'Nashik Onion Growers Desk',
    nameMr: 'नाशिक कांदा उत्पादक हेल्पडेस्क',
    phone: '0253-2571182',
    hoursEn: 'Mon–Sat · 9:00 AM – 6:00 PM',
    hoursMr: 'सोम–शनि · स. ९:०० – सायं. ६:००',
    noteEn: 'Links smallholders with verified local buyers and weighing yards.',
    noteMr: 'लहान शेतकऱ्यांना खात्रीशीर स्थानिक व्यापारी व वजन काट्याशी जोडते.',
    locationEn: 'Panchavati, Nashik',
    locationMr: 'पंचवटी, नाशिक',
  },
]

export const DEFAULT_STATE = {
  crop: 'onion',
  variety: 'Red',
  origin: 'dindori',
  dispatchDate: DEFAULT_DATE,
  qty: 10,
  freightMode: 'whole_truck',
  roundTrip: true,
  customRent: '', // optional override for pickup rent across selected trip
  spoilagePct: DEFAULT_SPOILAGE_PCT,
  lasalgaonAdat: false,
  varietyGate: true,
  dataMode: 'fresh', // 'fresh' | 'weekend_gap' | 'stale'
  v80Alert: false,
}

export const PRESETS = [
  {
    id: 'clear-winner',
    labelEn: 'Best Choice Today',
    labelMr: 'आजचा सर्वोत्तम बाजार',
    subEn: 'Clear Winner · 10 qtl Red Onion',
    subMr: 'स्पष्ट विजेता · १० क्विंटल लाल कांदा',
    tone: 'forest',
    state: { ...DEFAULT_STATE },
  },
  {
    id: 'below-qmin',
    labelEn: 'Small Load Flip',
    labelMr: 'लहान माल उलथापालथ',
    subEn: '5 qtl (below 6.1 qtl) flips to Pimpalgaon',
    subMr: '५ क्विंटलसाठी पिंपळगाव पुढे येते',
    tone: 'olive',
    state: { ...DEFAULT_STATE, qty: 5 },
  },
  {
    id: 'adat-flip',
    labelEn: 'Lasalgaon 4% Agent Fee Flip',
    labelMr: 'लासलगाव ४% आडत उलथापालथ',
    subEn: 'Lead flips to Pimpalgaon by just ₹104',
    subMr: 'पिंपळगाव फक्त ₹१०४ ने पुढे — जवळचा बरा',
    tone: 'ochre',
    state: { ...DEFAULT_STATE, lasalgaonAdat: true },
  },
  {
    id: 'variety-blocked',
    labelEn: 'Different Type Skipped',
    labelMr: 'वेगळे वाण वगळले',
    subEn: 'Pune Local ₹2,600 skipped safely',
    subMr: 'पुणे लोकल ₹२,६०० सुरक्षितपणे वगळले',
    tone: 'terra',
    state: { ...DEFAULT_STATE, varietyGate: true },
  },
  {
    id: 'sunday-gap',
    labelEn: 'Sunday / Holiday Gap',
    labelMr: 'रविवार / सुट्टीचा खंड',
    subEn: 'Still Fresh · Check opening hours',
    subMr: 'तरीही ताजा · वेळ एकदा तपासा',
    tone: 'ochre',
    state: { ...DEFAULT_STATE, dispatchDate: SUNDAY_DATE, dataMode: 'weekend_gap' },
  },
  {
    id: 'stale-v80',
    labelEn: 'Old Rate Warning',
    labelMr: 'जुना भाव चेतावणी',
    subEn: '6-day-old rate · Call before going',
    subMr: '६ दिवस जुना भाव · आधी फोन करा',
    tone: 'terra',
    state: { ...DEFAULT_STATE, dataMode: 'stale', v80Alert: true },
  },
]

export function formatINR(value) {
  if (!Number.isFinite(value)) return '₹0'
  const rounded = Math.round(value)
  const sign = rounded < 0 ? '-' : ''
  return `${sign}₹${Math.abs(rounded).toLocaleString('en-IN')}`
}

export function formatQtl(value) {
  return Number(value).toFixed(1).replace(/\.0$/, '')
}

function getMandiFreight(mandi, { qty, freightMode, roundTrip, customRent }) {
  if (freightMode === 'per_quintal') {
    const mult = roundTrip ? 2 : 1
    return mult * mandi.distanceKm * (SHARED_TEMPO_PER_KM_PER_QTL / 2) * qty * (roundTrip ? 1 : 1)
  }
  const parsedCustom = customRent !== '' && customRent !== null ? Number(customRent) : null
  if (parsedCustom !== null && Number.isFinite(parsedCustom) && parsedCustom > 0) {
    // Scale override proportionally by distance vs Lasalgaon? Better: apply direct override for 56 km trip or uniform pickup rent quote
    return parsedCustom
  }
  return (roundTrip ? 2 : 1) * mandi.distanceKm * TRUCK_RATE_PER_KM
}

/**
 * Exact shared-tempo per-qtl calculation:
 * round trip: 2 * distanceKm * 2 * qty = 4 * km * qty (equals full pickup at 10 qtl)
 */
function calcFreight(mandi, { qty, freightMode, roundTrip, customRent }) {
  const tripFactor = roundTrip ? 2 : 1
  if (freightMode === 'per_quintal') {
    return tripFactor * mandi.distanceKm * SHARED_TEMPO_PER_KM_PER_QTL * qty
  }
  const parsedCustom = customRent !== '' && customRent !== null ? Number(customRent) : null
  if (parsedCustom !== null && Number.isFinite(parsedCustom) && parsedCustom > 0) {
    return parsedCustom
  }
  return tripFactor * mandi.distanceKm * TRUCK_RATE_PER_KM
}

export function computeQMin({
  lasalgaonAdat = false,
  dataMode = 'fresh',
  roundTrip = true,
  spoilagePct = DEFAULT_SPOILAGE_PCT,
  customRent = '',
  freightMode = 'whole_truck',
} = {}) {
  if (freightMode !== 'whole_truck') return null
  const las = MANDIS.find((m) => m.id === 'lasalgaon')
  const pim = MANDIS.find((m) => m.id === 'pimpalgaon')
  const pLas = dataMode === 'stale' ? las.staleModalPrice : las.modalPrice
  const pPim = dataMode === 'stale' ? pim.staleModalPrice : pim.modalPrice
  const c = lasalgaonAdat ? LASALGAON_ADAT_RATE : 0
  const s = Math.max(0, Math.min(25, Number(spoilagePct) || 0)) / 100

  const tLas = calcFreight(las, { qty: 1, freightMode, roundTrip, customRent })
  const tPim = calcFreight(pim, { qty: 1, freightMode, roundTrip, customRent })

  const deltaSlope = (1 - s) * (pLas * (1 - c) - pPim)
  const deltaFreight = tLas - tPim
  if (deltaSlope <= 0) return null
  if (deltaFreight <= 0) return 0
  return deltaFreight / deltaSlope
}

export function computeCurveSeries({
  lasalgaonAdat = false,
  dataMode = 'fresh',
  roundTrip = true,
  spoilagePct = DEFAULT_SPOILAGE_PCT,
  customRent = '',
  freightMode = 'whole_truck',
} = {}) {
  const las = MANDIS.find((m) => m.id === 'lasalgaon')
  const pim = MANDIS.find((m) => m.id === 'pimpalgaon')
  const pLas = dataMode === 'stale' ? las.staleModalPrice : las.modalPrice
  const pPim = dataMode === 'stale' ? pim.staleModalPrice : pim.modalPrice
  const c = lasalgaonAdat ? LASALGAON_ADAT_RATE : 0
  const s = Math.max(0, Math.min(25, Number(spoilagePct) || 0)) / 100

  const points = []
  for (let q = 1; q <= 20; q += 1) {
    const tLas = calcFreight(las, { qty: q, freightMode, roundTrip, customRent })
    const tPim = calcFreight(pim, { qty: q, freightMode, roundTrip, customRent })
    const loading = q * HAMALI_TOLAI_PER_QTL
    const lasCash = q * (1 - s) * pLas * (1 - c) - loading - tLas
    const pimCash = q * (1 - s) * pPim - loading - tPim
    points.push({ q, lasCash, pimCash })
  }
  return points
}

export function computeTripAnalysis(rawState = DEFAULT_STATE, lang = 'en', liveRatesMap = null) {
  const state = { ...DEFAULT_STATE, ...rawState }
  const {
    qty,
    variety,
    dispatchDate,
    freightMode,
    roundTrip,
    customRent,
    spoilagePct,
    lasalgaonAdat,
    varietyGate,
    dataMode,
    v80Alert,
  } = state

  const parsedDate = dispatchDate ? new Date(`${dispatchDate}T12:00:00`) : null
  const isSunday =
    dispatchDate === SUNDAY_DATE ||
    (parsedDate && !Number.isNaN(parsedDate.getTime()) && parsedDate.getDay() === 0)
  const effectiveDataMode =
    dataMode === 'stale' ? 'stale' : isSunday || dataMode === 'weekend_gap' ? 'weekend_gap' : 'fresh'

  const s = Math.max(0, Math.min(25, Number(spoilagePct) || 0)) / 100
  const saleableQty = qty * (1 - s)
  const spoilageLossQtl = qty - saleableQty
  const hamaliTolai = qty * HAMALI_TOLAI_PER_QTL

  const rows = MANDIS.map((mandi) => {
    const liveRate = liveRatesMap?.[mandi.id]
    const useLive = Boolean(liveRate?.available && effectiveDataMode !== 'stale')
    const modalPrice = useLive
      ? liveRate.modal_price
      : effectiveDataMode === 'stale'
      ? mandi.staleModalPrice
      : mandi.modalPrice
    const sourceEn = useLive
      ? `${liveRate.source} · ${liveRate.freshness_status}`
      : mandi.sourceEn
    const sourceMr = useLive
      ? `${liveRate.source} · ${liveRate.freshness_status}`
      : mandi.sourceMr
    const freshDate = useLive ? liveRate.price_date : mandi.freshDate
    const freshDateMr = useLive ? liveRate.price_date : mandi.freshDateMr
    const adatRate = mandi.id === 'lasalgaon' && lasalgaonAdat ? LASALGAON_ADAT_RATE : 0
    const freight = calcFreight(mandi, { qty, freightMode, roundTrip, customRent })

    const headlineGross = qty * modalPrice
    const grossAfterLoss = saleableQty * modalPrice
    const spoilageValue = headlineGross - grossAfterLoss
    const adatAmount = grossAfterLoss * adatRate
    const otherDeductions = spoilageValue + hamaliTolai + adatAmount
    const netCash = grossAfterLoss - adatAmount - hamaliTolai - freight
    const varietyMismatch = mandi.variety !== variety
    const isBlocked = varietyGate && varietyMismatch

    return {
      ...mandi,
      sourceEn,
      sourceMr,
      freshDate,
      freshDateMr,
      freshnessStatus: useLive ? liveRate.freshness_status : effectiveDataMode === 'stale' ? 'Stale' : 'Demo',
      name: lang === 'mr' ? mandi.nameMr : mandi.nameEn,
      shortName: lang === 'mr' ? mandi.shortMr : mandi.shortEn,
      modalPrice,
      adatRate,
      adatAmount,
      freight,
      headlineGross,
      grossAfterLoss,
      spoilageValue,
      otherDeductions,
      hamaliTolai,
      saleableQty,
      spoilageLossQtl,
      netCash,
      varietyMismatch,
      isBlocked,
      dateLabel:
        effectiveDataMode === 'stale'
          ? lang === 'mr'
            ? mandi.staleDateMr
            : mandi.staleDate
          : lang === 'mr'
            ? mandi.freshDateMr
            : mandi.freshDate,
    }
  })

  const eligible = rows.filter((r) => !r.isBlocked).sort((a, b) => b.netCash - a.netCash)
  const blocked = rows.filter((r) => r.isBlocked)
  const winner = eligible[0] ?? null
  const runnerUp = eligible[1] ?? null
  const lead = winner && runnerUp ? winner.netCash - runnerUp.netCash : 0

  const enrichedEligible = eligible.map((row) => {
    if (!winner) return { ...row, breakEvenPrice: null, diffVsWinner: 0 }
    if (row.id === winner.id) return { ...row, breakEvenPrice: row.modalPrice, diffVsWinner: 0 }
    const denom = saleableQty * (1 - row.adatRate)
    const breakEvenPrice = denom > 0 ? (winner.netCash + row.freight + row.hamaliTolai) / denom : null
    return {
      ...row,
      breakEvenPrice,
      diffVsWinner: row.netCash - winner.netCash,
    }
  })

  const qMin = computeQMin({
    lasalgaonAdat,
    dataMode: effectiveDataMode,
    roundTrip,
    spoilagePct: s * 100,
    customRent,
    freightMode,
  })

  const curve = computeCurveSeries({
    lasalgaonAdat,
    dataMode: effectiveDataMode,
    roundTrip,
    spoilagePct: s * 100,
    customRent,
    freightMode,
  })

  const isCloseCall = winner && runnerUp ? lead <= CLOSE_CALL_THRESHOLD : false
  const isOverCapacity = qty > PICKUP_CAPACITY_QTL
  const isCustomRent = customRent !== '' && customRent !== null && Number(customRent) > 0

  // 4 Plain Verdicts + 4-Step Check Bar
  let verdictState = 'clear_winner'
  let summary = ''
  let alert = ''
  let freshnessTone = 'fresh' // 'fresh' | 'caution' | 'stale'

  const yeolaRow = enrichedEligible.find((r) => r.id === 'yeola')
  if (effectiveDataMode === 'stale' || v80Alert) {
    verdictState = 'call_first'
    freshnessTone = 'stale'
    summary =
      lang === 'mr'
        ? `हा भाव ६ दिवस जुना आहे. ${winner.nameMr} आघाडीवर दिसत असले तरी प्रत्यक्ष भाव ₹${winner.v80Spread}/क्विंटलने बदलू शकतो.`
        : `These rates are 6 days old. ${winner.nameEn} looks ahead, but live rates can swing by ±₹${winner.v80Spread}/qtl.`
    alert =
      lang === 'mr'
        ? 'माल भरण्यापूर्वी बाजार समितीला फोन करून आजचा ताजा भाव विचारा.'
        : 'Do not load your pickup on old rates — call the market committee first.'
  } else if (isCloseCall) {
    verdictState = 'too_close'
    freshnessTone = 'caution'
    summary =
      lang === 'mr'
        ? `${winner.nameMr} आणि ${runnerUp.nameMr} मध्ये फक्त ${formatINR(lead)} चा फरक आहे (₹500 च्या आत).`
        : `${winner.nameEn} and ${runnerUp.nameEn} differ by only ${formatINR(lead)} (within ₹500).`
    alert =
      lang === 'mr'
        ? lasalgaonAdat && Math.abs(qty - 10) < 0.05
          ? '४% आडतीमुळे लासलगावऐवजी पिंपळगाव फक्त ₹१०४ ने पुढे आले — जवळचा बाजार बरा.'
          : 'गाडीभाडे किंवा आडतीतील लहान बदलामुळे निर्णय बदलू शकतो. जवळचा बाजार निवडा.'
        : lasalgaonAdat && Math.abs(qty - 10) < 0.05
          ? 'With 4% Lasalgaon fee ON, Pimpalgaon pulls ahead by just ₹104 — staying near saves time and risk.'
          : 'A small shift in rent or fees can flip this winner. Staying near is usually safer.'
  } else if (
    isSunday ||
    effectiveDataMode === 'weekend_gap' ||
    !varietyGate ||
    freightMode === 'per_quintal' ||
    isCustomRent
  ) {
    verdictState = 'likely_winner'
    freshnessTone = 'caution'
    summary =
      lang === 'mr'
        ? `${winner.nameMr} मध्ये अंदाजे ${formatINR(winner.netCash)} हातात येतील (${runnerUp.nameMr} पेक्षा +${formatINR(lead)} जास्त).`
        : `${winner.nameEn} leaves about ${formatINR(winner.netCash)} in hand (+${formatINR(lead)} more than ${runnerUp.nameEn}).`
    if (isSunday || effectiveDataMode === 'weekend_gap') {
      alert =
        lang === 'mr'
          ? 'रविवारी बहुतांश बाजार समित्या बंद असतात. सोमवारच्या लिलावाची वेळ एकदा तपासा.'
          : 'Most Nashik markets stay closed on Sundays. Confirm Monday auction timings before leaving.'
    } else if (!varietyGate) {
      alert =
        lang === 'mr'
          ? 'सारख्याच वाणाची तुलना बंद असल्याने पुणे (लोकल) यादीत आले आहे — तुलना करताना काळजी घ्या.'
          : 'Same-type check is OFF: Pune (Local) is listed beside Red Onion markets.'
    } else if (isCustomRent) {
      alert =
        lang === 'mr'
          ? `तुम्ही दिलेले ${formatINR(Number(customRent))} गाडीभाडे सर्व बाजारांसाठी लागू केले आहे. प्रत्येक अंतराचे भाडे वेगळे तपासा.`
          : `Using your custom ${formatINR(Number(customRent))} pickup rent across markets. Double-check actual driver quotes.`
    } else {
      alert =
        lang === 'mr'
          ? 'प्रति-क्विंटल शेअर्ड भाडे अंदाजित (₹४/किमी/क्विंटल) आहे. FPO कडून प्रत्यक्ष दर विचारा.'
          : 'Shared per-quintal rent is an estimate (₹4/km/qtl round trip). Confirm with your local FPO.'
    }
  } else {
    verdictState = 'clear_winner'
    freshnessTone = 'fresh'
    summary =
      lang === 'mr'
        ? `सर्व खर्च वजा करून ${winner.nameMr} मध्ये ${formatINR(winner.netCash)} हातात येतील (${runnerUp.nameMr} पेक्षा +${formatINR(lead)} जास्त).`
        : `After pickup rent, loss, and loading, ${winner.nameEn} leaves ${formatINR(winner.netCash)} in hand (+${formatINR(lead)} more than ${runnerUp.nameEn}).`
    if (yeolaRow && yeolaRow.id !== winner.id && yeolaRow.breakEvenPrice) {
      alert =
        lang === 'mr'
          ? `येवल्याचा भाव जास्त (${formatINR(yeolaRow.modalPrice)}) असला तरी भाडे ${formatINR(yeolaRow.freight)} मुळे बरोबरीसाठी ${formatINR(yeolaRow.breakEvenPrice)}/क्विंटल भाव हवा.`
          : `Yeola’s rate is highest (${formatINR(yeolaRow.modalPrice)}/qtl), yet after ${formatINR(yeolaRow.freight)} pickup rent it needs ${formatINR(yeolaRow.breakEvenPrice)}/qtl just to match.`
    }
  }

  // 4-step check bar status ('ok' | 'warn' | 'bad')
  const checkSteps = [
    {
      id: 'sameType',
      status: varietyGate ? 'ok' : 'warn',
    },
    {
      id: 'freshRate',
      status: effectiveDataMode === 'stale' ? 'bad' : isSunday || effectiveDataMode === 'weekend_gap' ? 'warn' : 'ok',
    },
    {
      id: 'worthTrip',
      status: effectiveDataMode === 'stale' ? 'warn' : isCloseCall ? 'warn' : 'ok',
    },
    {
      id: 'steadyRecord',
      status: v80Alert || effectiveDataMode === 'stale' ? 'bad' : 'ok',
    },
  ]

  // Unused helper reference guard kept clean via getMandiFreight export
  void getMandiFreight

  return {
    state,
    qty,
    saleableQty,
    spoilageLossQtl,
    spoilagePct: s * 100,
    hamaliTolai,
    freightMode,
    roundTrip,
    lasalgaonAdat,
    varietyGate,
    isSunday,
    effectiveDataMode,
    v80Alert,
    isCustomRent,
    qMin,
    curve,
    isCloseCall,
    isOverCapacity,
    winner,
    runnerUp,
    lead,
    eligible: enrichedEligible,
    blocked,
    allMandis: [...enrichedEligible, ...blocked],
    verdict: {
      state: verdictState,
      freshnessTone,
      summary,
      alert,
    },
    checkSteps,
  }
}
