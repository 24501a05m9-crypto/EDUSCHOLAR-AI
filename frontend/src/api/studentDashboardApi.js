import axiosClient from './axiosClient';
import { getPublicScholarshipById } from './scholarshipApi';

export const PROFILE_FIELDS = [
  'date_of_birth',
  'gender',
  'state',
  'district',
  'category',
  'annual_family_income',
  'education_level',
  'course',
  'institution_id',
  'academic_percentage',
  'current_year',
];

export function calculateProfileCompletion(profile) {
  if (!profile) {
    return { percentage: 0, filled: 0, total: PROFILE_FIELDS.length };
  }
  const filled = PROFILE_FIELDS.filter((field) => {
    const val = profile[field];
    return val !== null && val !== undefined && String(val).trim() !== '';
  }).length;
  return {
    percentage: Math.round((filled / PROFILE_FIELDS.length) * 100),
    filled,
    total: PROFILE_FIELDS.length,
  };
}

export async function getMyProfile() {
  const { data } = await axiosClient.get('/students/profile');
  return data;
}

export async function getMyEligibilityResults() {
  const { data } = await axiosClient.get('/eligibility/results');
  return data;
}

export async function getMySavedScholarships() {
  const { data } = await axiosClient.get('/saved-scholarships/');
  return data;
}

export async function getMyApplications() {
  const { data } = await axiosClient.get('/applications/my');
  return data;
}

export async function loadScholarshipMap(scholarshipIds) {
  const uniqueIds = [...new Set(scholarshipIds.filter(Boolean))];
  const map = {};
  await Promise.allSettled(
    uniqueIds.map(async (id) => {
      const sch = await getPublicScholarshipById(id);
      map[id] = sch;
    }),
  );
  return map;
}

export async function fetchStudentDashboardData() {
  let profile = null;
  try {
    profile = await getMyProfile();
  } catch (err) {
    if (err?.response?.status === 404) {
      return {
        profile: null,
        hasProfile: false,
        eligibilityResults: [],
        savedScholarships: [],
        applications: [],
        scholarshipsById: {},
        warnings: [],
      };
    }
    throw err;
  }

  const [eligibilityRes, savedRes, applicationsRes] = await Promise.allSettled([
    getMyEligibilityResults(),
    getMySavedScholarships(),
    getMyApplications(),
  ]);

  const warnings = [];
  const eligibilityResults =
    eligibilityRes.status === 'fulfilled' ? eligibilityRes.value : [];
  if (eligibilityRes.status === 'rejected') {
    warnings.push('Could not load eligibility results.');
  }

  const savedScholarships =
    savedRes.status === 'fulfilled' ? savedRes.value : [];
  if (savedRes.status === 'rejected') {
    warnings.push('Could not load saved scholarships.');
  }

  const applications =
    applicationsRes.status === 'fulfilled' ? applicationsRes.value : [];
  if (applicationsRes.status === 'rejected') {
    warnings.push('Could not load applications.');
  }

  const neededScholarshipIds = [
    ...applications.slice(0, 5).map((item) => item.scholarship_id),
    ...eligibilityResults.slice(0, 5).map((item) => item.scholarship_id),
    ...savedScholarships.slice(0, 10).map((item) => item.scholarship_id),
  ];
  const scholarshipsById = await loadScholarshipMap(neededScholarshipIds);

  return {
    profile,
    hasProfile: true,
    eligibilityResults,
    savedScholarships,
    applications,
    scholarshipsById,
    warnings,
  };
}
