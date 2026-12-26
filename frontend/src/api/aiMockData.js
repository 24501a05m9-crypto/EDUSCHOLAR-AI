/**
 * Temporary frontend-only preview data for AI Assistant and Recommendations.
 * Replaced automatically when VITE_AI_USE_MOCK=false and the backend implements:
 *   - POST /api/v1/ai/chat
 *   - GET  /api/v1/ai/recommendations
 *   - POST /api/v1/ai/recommendations/refresh
 *
 * No fabricated citations, official URLs, or live scores are claimed as real.
 */

export function buildMockChatResponse(message) {
  const lower = String(message || '').toLowerCase();

  let answer =
    'Preview mode is active because the AI backend endpoint (POST /api/v1/ai/chat) is not connected yet. Once connected, answers will be generated solely from verified records in the EduScholar AI database.';
  let followUps = [
    'Which scholarships match my profile?',
    'Explain eligibility rules in simple terms.',
    'How do I complete my profile for better matches?',
  ];

  if (lower.includes('document')) {
    answer =
      'Preview mode: Required documents vary by scholarship provider. Once the AI backend is connected, this assistant will cite the exact document list retrieved from each scholarship’s official source record.';
    followUps = [
      'How do I check my application status?',
      'Which scholarships are closing soon?',
    ];
  } else if (lower.includes('eligib')) {
    answer =
      'Preview mode: Eligibility in EduScholar AI compares your profile (state, district, gender, category, income, percentage, course, academic year, and institution type) against scholarship rules. Missing profile fields return INCOMPLETE instead of auto-rejecting you.';
    followUps = [
      'Update my student profile',
      'Show my eligibility check history',
    ];
  } else if (lower.includes('apply') || lower.includes('procedure')) {
    answer =
      'Preview mode: To apply, open a published scholarship with an active deadline, run an eligibility check, and submit your EduScholar AI application. Always complete any external submission on the provider’s official portal listed on the scholarship page.';
    followUps = [
      'What happens after I submit an application?',
      'Can I withdraw a submitted application?',
    ];
  }

  return {
    is_mock: true,
    answer,
    sources: [],
    supporting_excerpts: [
      {
        title: 'Preview Placeholder',
        excerpt:
          'Supporting excerpts and official source URLs from the RAG backend will appear here once POST /api/v1/ai/chat is implemented.',
        source_url: null,
        last_verified: null,
      },
    ],
    related_scholarships: [],
    last_verified: null,
    follow_up_suggestions: followUps,
  };
}

export function buildMockRecommendationsResponse(refreshed = false) {
  return {
    is_mock: true,
    generated_at: new Date().toISOString(),
    refreshed,
    disclaimer:
      'Preview data only. Real personalized recommendations and relevance scores will come from GET /api/v1/ai/recommendations once the AI backend is connected.',
    items: [
      {
        scholarship_id: null,
        title: '[Demo Preview] State Merit Undergraduate Grant',
        provider: 'Sample Provider (Mock)',
        amount: 50000,
        application_deadline: null,
        eligibility_status: 'ELIGIBLE',
        relevance_score: null,
        explanation:
          'Demo card showing how an ELIGIBLE recommendation appears with explanation text once the backend connects.',
        official_url: null,
        last_verified: null,
        is_mock: true,
      },
      {
        scholarship_id: null,
        title: '[Demo Preview] Income-Based Technical Scholarship',
        provider: 'Sample Provider (Mock)',
        amount: 35000,
        application_deadline: null,
        eligibility_status: 'INCOMPLETE_PROFILE',
        relevance_score: null,
        explanation:
          'Demo card showing how missing student profile details are flagged as INCOMPLETE PROFILE instead of being rejected.',
        official_url: null,
        last_verified: null,
        is_mock: true,
      },
      {
        scholarship_id: null,
        title: '[Demo Preview] National Research Fellowship',
        provider: 'Sample Provider (Mock)',
        amount: 75000,
        application_deadline: null,
        eligibility_status: 'POTENTIALLY_ELIGIBLE',
        relevance_score: null,
        explanation:
          'Demo card showing a POTENTIALLY ELIGIBLE recommendation awaiting final criterion verification.',
        official_url: null,
        last_verified: null,
        is_mock: true,
      },
      {
        scholarship_id: null,
        title: '[Demo Preview] Postgraduate Humanities Award',
        provider: 'Sample Provider (Mock)',
        amount: 40000,
        application_deadline: null,
        eligibility_status: 'NOT_ELIGIBLE',
        relevance_score: null,
        explanation:
          'Demo card showing that an ineligible scholarship is always clearly labeled NOT ELIGIBLE regardless of relevance.',
        official_url: null,
        last_verified: null,
        is_mock: true,
      },
    ],
  };
}
