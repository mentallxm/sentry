import { createApp } from 'vue'
import ElementPlus from 'element-plus'
import 'element-plus/dist/index.css'
import App from './examples/greeting/App.vue'

createApp(App).use(ElementPlus).mount('#app')
