// Runs on every page of the Android app: back button, splash screen and notification taps.
const Cap = window.Capacitor;
const native = Cap && Cap.isNativePlatform && Cap.isNativePlatform();

if (native && Cap.Plugins) {
  const { App, SplashScreen, LocalNotifications } = Cap.Plugins;
  SplashScreen?.hide().catch(() => {});

  App?.addListener("backButton", ({ canGoBack }) => {
    const path = location.pathname;
    const isHome = ["/app/index.html", "/welcome/index.html", "/pro/index.html", "/admin/index.html"].includes(path);
    if (canGoBack && !isHome) history.back();
    else App.exitApp();
  });

  LocalNotifications?.addListener("localNotificationActionPerformed", (action) => {
    const url = action.notification?.extra?.url;
    if (url) location.href = url;
  });
}
