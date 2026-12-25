/**
 * Runtime configuration, storage keys, and locked 1->15 five-stage chapter registry.
 * Strictly aligned with server/src/softexam_server/config.py (AGENTS.md Guardrail #2).
 */

const DEFAULT_API_BASE_URL = 'http://127.0.0.1:8000';
const DEFAULT_SUBSCRIBE_TEMPLATE_ID = 'tpl_ebbinghaus_review';
const CLIENT_VERSION = '1.0.0';

const STORAGE_KEYS = {
  API_BASE_URL: 'rk_api_base_url',
  SETTINGS: 'rk_user_settings',
  AUTH: 'rk_auth_session',
  PROGRESS_MAP: 'rk_progress_map',
  DAILY_ACTIVITY: 'rk_daily_activity',
  PENDING_SYNC_QUEUE: 'rk_pending_sync_queue',
  PENDING_FEEDBACK_QUEUE: 'rk_pending_feedback_queue',
  MOCK_SESSION: 'rk_mock_session',
  MOCK_HISTORY: 'rk_mock_history',
  PACK_META: 'rk_pack_meta',
  PACK_CHAPTER_PREFIX: 'rk_pack_ch_',
  PACK_VOCAB: 'rk_pack_vocab',
  VOCAB_PROGRESS: 'rk_vocab_progress',
  WEAK_PROFILE: 'rk_weak_profile',
  SEASON_ARCHIVES: 'rk_season_archives',
  RAG_CACHE: 'rk_rag_cache',
  ONBOARDED: 'rk_onboarded'
};

const STAGES = [
  {
    stageNo: 1,
    title: '阶段一 · 底层地基（1–2章）',
    shortName: '底层地基',
    scoreLabel: '12分',
    desc: '1.计算机系统 · 2.程序设计语言',
    chapterIds: [1, 2],
    grad: 'linear-gradient(145deg, #0A84FF, #0062CC)',
    iconChar: 'CPU'
  },
  {
    stageNo: 2,
    title: '阶段二 · 速拿高ROI（3–4章）',
    shortName: '速拿高ROI',
    scoreLabel: '9分',
    desc: '3.知识产权 · 4.数据库',
    chapterIds: [3, 4],
    grad: 'linear-gradient(145deg, #30D158, #1B9A3D)',
    iconChar: 'DB'
  },
  {
    stageNo: 3,
    title: '阶段三 · 面向对象体系（5–7章）',
    shortName: '面向对象体系',
    scoreLabel: '11分',
    desc: '5.面向对象 · 6.UML · 7.设计模式',
    chapterIds: [5, 6, 7],
    grad: 'linear-gradient(145deg, #5E5CE6, #AF52DE)',
    iconChar: 'OO'
  },
  {
    stageNo: 4,
    title: '阶段四 · 系统工程大头（8–10章）',
    shortName: '系统工程大头',
    scoreLabel: '20分',
    desc: '8.操作系统 · 9.结构化 · 10.软件工程',
    chapterIds: [8, 9, 10],
    grad: 'linear-gradient(145deg, #FF9F0A, #D97706)',
    iconChar: 'SE'
  },
  {
    stageNo: 5,
    title: '阶段五 · 网安与收官（11–15章）',
    shortName: '网安与收官',
    scoreLabel: '24分',
    desc: '网安10分 · 数据结构/算法后置 · 专业英语',
    chapterIds: [11, 12, 13, 14, 15],
    grad: 'linear-gradient(145deg, #BF5AF2, #9734CB)',
    iconChar: 'NET'
  }
];

const CHAPTER_REGISTRY = [
  { chapterId: 1,  stageNo: 1, stageName: '底层地基',     name: '计算机系统',     scoreLabel: '5-6分',    scoreVal: 5.5, grad: 'linear-gradient(145deg,#0A84FF,#0062CC)' },
  { chapterId: 2,  stageNo: 1, stageName: '底层地基',     name: '程序设计语言',   scoreLabel: '固定6分',  scoreVal: 6.0, grad: 'linear-gradient(145deg,#5E5CE6,#4238CA)' },
  { chapterId: 3,  stageNo: 2, stageName: '速拿高ROI',    name: '知识产权',       scoreLabel: '2-3分',    scoreVal: 2.5, grad: 'linear-gradient(145deg,#00D4FF,#0084B4)' },
  { chapterId: 4,  stageNo: 2, stageName: '速拿高ROI',    name: '数据库',         scoreLabel: '固定6分',  scoreVal: 6.0, grad: 'linear-gradient(145deg,#FF375F,#D91E48)' },
  { chapterId: 5,  stageNo: 3, stageName: '面向对象体系', name: '面向对象',       scoreLabel: '3-4分',    scoreVal: 3.5, grad: 'linear-gradient(145deg,#BF5AF2,#9734CB)' },
  { chapterId: 6,  stageNo: 3, stageName: '面向对象体系', name: 'UML',            scoreLabel: '3-4分',    scoreVal: 3.5, grad: 'linear-gradient(145deg,#32ADE6,#007AFF)' },
  { chapterId: 7,  stageNo: 3, stageName: '面向对象体系', name: '设计模式',       scoreLabel: '固定4分',  scoreVal: 4.0, grad: 'linear-gradient(145deg,#FF9F0A,#D97706)' },
  { chapterId: 8,  stageNo: 4, stageName: '系统工程大头', name: '操作系统',       scoreLabel: '固定6分',  scoreVal: 6.0, grad: 'linear-gradient(145deg,#FF453A,#C81E1E)' },
  { chapterId: 9,  stageNo: 4, stageName: '系统工程大头', name: '结构化开发',     scoreLabel: '3-4分',    scoreVal: 3.5, grad: 'linear-gradient(145deg,#30D158,#1B9A3D)' },
  { chapterId: 10, stageNo: 4, stageName: '系统工程大头', name: '软件工程',       scoreLabel: '10分左右', scoreVal: 10.0, grad: 'linear-gradient(145deg,#FA114F,#B91C1C)' },
  { chapterId: 11, stageNo: 5, stageName: '网安与收官',   name: '信息安全',       scoreLabel: '5分左右',  scoreVal: 5.0, grad: 'linear-gradient(145deg,#30B0C7,#0E7490)' },
  { chapterId: 12, stageNo: 5, stageName: '网安与收官',   name: '计算机网络',     scoreLabel: '固定5分',  scoreVal: 5.0, grad: 'linear-gradient(145deg,#007AFF,#1D4ED8)' },
  { chapterId: 13, stageNo: 5, stageName: '网安与收官',   name: '数据结构',       scoreLabel: '5分左右',  scoreVal: 5.0, grad: 'linear-gradient(145deg,#5856D6,#3730A3)' },
  { chapterId: 14, stageNo: 5, stageName: '网安与收官',   name: '算法',           scoreLabel: '4-5分',    scoreVal: 4.5, grad: 'linear-gradient(145deg,#8E8E93,#48484A)' },
  { chapterId: 15, stageNo: 5, stageName: '网安与收官',   name: '计算机专业英语', scoreLabel: '固定5分',  scoreVal: 5.0, grad: 'linear-gradient(145deg,#AF52DE,#7E22CE)' }
];

const CHAPTER_NAME_MAP = {};
CHAPTER_REGISTRY.forEach((ch) => {
  CHAPTER_NAME_MAP[ch.chapterId] = ch.name;
});

module.exports = {
  DEFAULT_API_BASE_URL,
  DEFAULT_SUBSCRIBE_TEMPLATE_ID,
  CLIENT_VERSION,
  STORAGE_KEYS,
  STAGES,
  CHAPTER_REGISTRY,
  CHAPTER_NAME_MAP
};
