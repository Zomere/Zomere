import { createApp } from 'vue'
import { createPinia } from 'pinia'
import ElementPlus from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/dist/index.css'
import './styles/main.css'
import App from './App.vue'
import router from './router'
import { useAuthStore } from './stores/auth'
import { useDirectoryStore } from './stores/directory'
const app=createApp(App)
app.use(createPinia()).use(ElementPlus,{locale:zhCn}).use(router)
window.addEventListener('qg-unauthorized',()=>{useAuthStore().logout();useDirectoryStore().reset();void router.replace('/login')})
app.mount('#app')
