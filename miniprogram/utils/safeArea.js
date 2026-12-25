/**
 * WeChat native capsule & safe-area metric calculator.
 * Enforces >= 96px right clearance for WeChat's native top-right capsule button.
 */

const MIN_CAPSULE_CLEARANCE_PX = 96;

function getSafeAreaMetrics(wxApi) {
  const api = wxApi || (typeof wx !== 'undefined' ? wx : null);
  let windowInfo = {
    windowWidth: 375,
    windowHeight: 812,
    statusBarHeight: 44,
    pixelRatio: 2,
    safeArea: { top: 44, bottom: 778, left: 0, right: 375 }
  };

  if (api) {
    try {
      if (typeof api.getWindowInfo === 'function') {
        const info = api.getWindowInfo();
        if (info && info.windowWidth) {
          windowInfo = Object.assign({}, windowInfo, info);
        }
      } else if (typeof api.getSystemInfoSync === 'function') {
        const sys = api.getSystemInfoSync();
        if (sys && sys.windowWidth) {
          windowInfo = Object.assign({}, windowInfo, sys);
        }
      }
    } catch (_err) {
      // Fallback to defaults
    }
  }

  let menuButton = {
    top: (windowInfo.statusBarHeight || 44) + 4,
    height: 32,
    width: 87,
    left: (windowInfo.windowWidth || 375) - 94,
    right: (windowInfo.windowWidth || 375) - 7
  };

  if (api && typeof api.getMenuButtonBoundingClientRect === 'function') {
    try {
      const rect = api.getMenuButtonBoundingClientRect();
      if (rect && rect.height > 0 && rect.width > 0) {
        menuButton = rect;
      }
    } catch (_err) {
      // Keep default menu button metrics
    }
  }

  const statusBarHeight = Number(windowInfo.statusBarHeight) || 20;
  const windowWidth = Number(windowInfo.windowWidth) || 375;
  const windowHeight = Number(windowInfo.windowHeight) || 667;
  const capsuleTop = Math.max(statusBarHeight, Number(menuButton.top) || (statusBarHeight + 4));
  const capsuleHeight = Math.max(28, Number(menuButton.height) || 32);
  const gapTop = Math.max(4, capsuleTop - statusBarHeight);
  const navBottomGap = Math.max(8, gapTop);
  const navContentHeight = Math.max(40, capsuleHeight + gapTop + navBottomGap);
  const navTotalHeight = capsuleTop + capsuleHeight + navBottomGap;
  const rawRightClearance = windowWidth - menuButton.left + 8;
  const capsuleRightClearance = Math.max(MIN_CAPSULE_CLEARANCE_PX, Math.ceil(rawRightClearance));
  const safeBottom = windowInfo.safeArea && typeof windowInfo.safeArea.bottom === 'number'
    ? Math.max(0, windowHeight - windowInfo.safeArea.bottom)
    : 0;

  return {
    statusBarHeight,
    navContentHeight,
    navTotalHeight,
    navBottomGap,
    capsuleTop,
    capsuleHeight,
    capsuleWidth: menuButton.width,
    capsuleRightClearance,
    windowWidth,
    windowHeight,
    pixelRatio: Number(windowInfo.pixelRatio) || 2,
    safeBottom
  };
}

module.exports = {
  MIN_CAPSULE_CLEARANCE_PX,
  getSafeAreaMetrics
};
