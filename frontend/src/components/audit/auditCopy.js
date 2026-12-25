/**
 * Bilingual copy for the Audit & Evidence components (owned by Member 4).
 * Kept outside i18n.js so Member 3's farmer copy is not touched.
 */

export const AUDIT_COPY = {
  en: {
    badge: 'Judge Audit Mode',
    title: 'Evidence, Audit Ledger & Backtest',
    sub: 'Everything behind the Farmer View verdict: gate-by-gate logs, the rupee ledger, the raw variety rows, the data audit, and the 30-day walk-forward backtest.',
    demoNote:
      'Demo inputs only. This view mirrors the Dindori worked example; no value here is live market data.',

    ledgerTitle: 'Gate-by-Gate Audit Ledger',
    ledgerSub: 'Gates are applied in strict order: Variety Match → Freshness & V80 → Profit Lead → Paired Win-Rate.',
    ledgerEmpty: 'Load a scenario in Check Mandi to see the audit trace.',

    cashTitle: 'Line-by-Line Rupee Ledger',
    cashSub: 'Every rupee from the modal quote to cash in hand, per mandi. Blocked rows are kept for audit.',
    colMandi: 'Mandi',
    colKm: 'One-way km',
    colVariety: 'Variety state',
    colProvenance: 'Provenance',
    colPriceDate: 'Price date',
    colFetchedAt: 'Fetched at',
    colModal: 'Modal ₹/qtl',
    colSaleable: 'Saleable qtl',
    colSpoilage: 'Spoilage loss ₹',
    colHandling: 'Hamali + tolai ₹',
    colAdat: 'Adat',
    colFreight: 'Truck T ₹',
    colNet: 'Net cash ₹',
    colBreakEven: 'Break-even ₹/qtl',
    colArrivals: 'Arrivals',
    colV80: 'V80 spread ₹/qtl',

    blockedTitle: 'Blocked at Gate 1 (Variety Mismatch)',
    blockedSub: 'These rows are excluded from ranking, but the raw record is preserved for the judge.',
    blockedTag: 'Excluded — not ranked',
    blockedRaw: 'Raw record',
    blockedReason: 'Reason',
    blockedNoRows: 'No mandi was blocked for this scenario. Turn “Match Same Type Only” off in Compare Markets to see a mismatch be excluded.',

    auditTitle: 'Data Pipeline Audit',
    auditSub: 'Output of the ingest and audit script (data_audit.csv): downloaded, valid, duplicate, invalid, unmatched and missing-date counts.',
    pending: 'Pending run',
    pendingHint: 'Value is populated from generated artifacts. No number is shown until then.',
    pytestLabel: 'Pytest verification',

    ablationTitle: '30-Day Walk-Forward Backtest & Ablations',
    ablationSub: 'Day t uses only data from day t − 1 or earlier. Four strategies plus three rupee-regret ablations and one integrity ablation.',
    colStrategy: 'Strategy / Configuration',
    colRegret: 'Avg regret vs. hindsight best ₹',
    colSavings: 'Net savings vs. Full BhavDisha ₹',
    colCoverage: 'Coverage %',
    colAbstention: 'Abstention %',
    reference: 'Reference',
    integrityTitle: 'Variety Gate Integrity Ablation',
    varietyFlips: 'Mismatched-variety recommendation flips',
    footnote:
      'Measured results are populated from backtest_results.json and data_audit.csv. Illustrative demo values are never shown in this panel.',
  },
  mr: {
    badge: 'न्यायाधीश ऑडिट मोड',
    title: 'पुरावा, ऑडिट नोंद व बॅकटेस्ट',
    sub: 'शेतकऱ्याच्या निकालामागची सर्व माहिती: प्रत्येक टप्प्याची नोंद, रुपयांचा हिशोब, वाणाच्या मूळ नोंदी, डेटा ऑडिट आणि ३० दिवसांची बॅकटेस्ट.',
    demoNote:
      'फक्त डेमो माहिती. हे पान दिंडोरीच्या उदाहरणाशी जुळते; इथला कोणताही आकडा प्रत्यक्ष बाजारभाव नाही.',

    ledgerTitle: 'टप्प्यानुसार ऑडिट नोंद',
    ledgerSub: 'टप्पे याच क्रमाने लागू होतात: वाण जुळवणी → ताजेपणा व V80 → नफ्याचे अंतर → जुनी जिंकण्याची टक्केवारी.',
    ledgerEmpty: 'ऑडिट नोंद पाहण्यासाठी “बाजार तपासा” मध्ये प्रसंग निवडा.',

    cashTitle: 'रुपयांचा ओळीनुसार हिशोब',
    cashSub: 'बाजारभावापासून हातातल्या पैशापर्यंत प्रत्येक रुपया, प्रत्येक बाजारासाठी. वगळलेल्या नोंदीही ऑडिटसाठी ठेवल्या आहेत.',
    colMandi: 'बाजार',
    colKm: 'एकतर्फी किमी',
    colVariety: 'वाण स्थिती',
    colProvenance: 'स्रोत',
    colPriceDate: 'भाव दिनांक',
    colFetchedAt: 'मिळवलेली वेळ',
    colModal: 'दर ₹/क्विं.',
    colSaleable: 'विक्रीयोग्य क्विं.',
    colSpoilage: 'घट नुकसान ₹',
    colHandling: 'हमाली + तोलाई ₹',
    colAdat: 'आडत',
    colFreight: 'गाडीभाडे ₹',
    colNet: 'हातातले ₹',
    colBreakEven: 'ब्रेक-ईव्हन ₹/क्विं.',
    colArrivals: 'आवक',
    colV80: 'V80 चढ-उतार ₹/क्विं.',

    blockedTitle: 'पहिल्या टप्प्यात वगळले (वाण जुळले नाही)',
    blockedSub: 'ही नोंदी क्रमवारीतून वगळली आहेत, पण मूळ नोंद न्यायाधीशांसाठी जतन केली आहे.',
    blockedTag: 'वगळले — क्रमवारीत नाही',
    blockedRaw: 'मूळ नोंद',
    blockedReason: 'कारण',
    blockedNoRows: 'या प्रसंगात कोणताही बाजार वगळला नाही. “सारख्याच वाणाची तुलना” बंद केल्यास वेगळे वाण वगळलेले दिसेल.',

    auditTitle: 'डेटा ऑडिट',
    auditSub: 'डेटा गोळा करून तपासणारा स्क्रिप्ट (data_audit.csv) याची नोंद: मिळवलेल्या, बरोबर, दुहेरी, चुकीच्या, न जुळलेल्या व गहाळ तारखांची संख्या.',
    pending: 'निकाल बाकी',
    pendingHint: 'हा आकडा तयार झालेल्या फाइलमधून भरला जाईल. तोपर्यंत कोणताही आकडा दाखवला जात नाही.',
    pytestLabel: 'pytest तपासणी',

    ablationTitle: '३० दिवसांची बॅकटेस्ट व तुलना',
    ablationSub: 'दिवस t साठी फक्त t − 1 किंवा त्यापूर्वीचा डेटा वापरला जातो. चार रणनीती, तीन रुपयांच्या तोट्याच्या तुलना आणि एक अखंडता तपासणी.',
    colStrategy: 'रणनीती / पर्याय',
    colRegret: 'सर्वोत्तमपेक्षा सरासरी तोटा ₹',
    colSavings: 'पूर्ण भावदिशेपेक्षा फायदा ₹',
    colCoverage: 'व्याप्ती %',
    colAbstention: 'थांबण्याचे %',
    reference: 'संदर्भ',
    integrityTitle: 'वाण जुळवणी अखंडता तपासणी',
    varietyFlips: 'चुकीच्या वाणाची शिफारस किती वेळा बदलली',
    footnote:
      'मोजलेले निकाल backtest_results.json आणि data_audit.csv मधून भरले जातात. या भागात नमुना आकडे कधीही दाखवले जात नाहीत.',
  },
}
