import { createApp } from 'vue'
import { createPinia } from 'pinia'
import App from './App.vue'
import router from './router'
import { setUnauthorizedHandler } from './api/client'
import { useAuth } from './stores/auth'
import '@fortawesome/fontawesome-free/css/all.min.css'
import './style.css'
import './php-theme.css'

const app = createApp(App)
app.use(createPinia())
const auth = useAuth()
setUnauthorizedHandler(() => {
  if (auth.loggingOut) return
  auth.clear()
  const r = router.currentRoute.value
  if (!r.meta.public) router.replace({ name: 'login', query: { next: r.fullPath } })
})
// load the session BEFORE the router's first navigation, so deep links survive a page reload
auth.load().finally(() => { app.use(router); app.mount('#app') })
