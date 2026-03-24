<template>
  <div>
    <h2 style="margin-bottom:1rem">Nuevo Scrape</h2>

    <form class="card" @submit.prevent="submit">
      <!-- URL -->
      <label for="url">URL del sitio WordPress *</label>
      <input id="url" v-model="form.url" type="text" placeholder="https://example.com" required />

      <div class="form-grid">
        <div>
          <label for="depth">Profundidad máxima (0 = sin límite)</label>
          <input id="depth" v-model.number="form.max_depth" type="number" min="0" />
        </div>
        <div>
          <label for="concurrency">Concurrencia</label>
          <input id="concurrency" v-model.number="form.concurrency" type="number" min="1" max="20" />
        </div>
      </div>

      <div class="form-grid">
        <div>
          <label for="delay">Delay entre peticiones (s)</label>
          <input id="delay" v-model.number="form.delay" type="number" min="0" step="0.1" />
        </div>
        <div>
          <label for="newDomain">Nuevo dominio (opcional)</label>
          <input id="newDomain" v-model="form.new_domain" type="text" placeholder="static.example.com" />
        </div>
      </div>

      <div class="checkbox-row">
        <input id="relative" v-model="form.use_relative_paths" type="checkbox" />
        <label for="relative">Usar rutas relativas</label>
      </div>

      <!-- Downloads -->
      <h3 style="margin:1rem 0 0.5rem;font-size:0.95rem">Descargas</h3>
      <div style="display:flex;gap:1.5rem;flex-wrap:wrap">
        <div class="checkbox-row">
          <input id="dl_images" v-model="form.download_images" type="checkbox" />
          <label for="dl_images">Imágenes</label>
        </div>
        <div class="checkbox-row">
          <input id="dl_css" v-model="form.download_css" type="checkbox" />
          <label for="dl_css">CSS</label>
        </div>
        <div class="checkbox-row">
          <input id="dl_js" v-model="form.download_js" type="checkbox" />
          <label for="dl_js">JavaScript</label>
        </div>
        <div class="checkbox-row">
          <input id="dl_fonts" v-model="form.download_fonts" type="checkbox" />
          <label for="dl_fonts">Fuentes</label>
        </div>
      </div>

      <!-- Auth -->
      <h3 style="margin:1rem 0 0.5rem;font-size:0.95rem">Autenticación (opcional)</h3>
      <label for="authMethod">Método</label>
      <select id="authMethod" v-model="form.auth_method">
        <option :value="null">Ninguno</option>
        <option value="login">Login WP</option>
        <option value="cookies">Archivo de cookies</option>
      </select>

      <div v-if="form.auth_method === 'login'" class="form-grid">
        <div>
          <label for="wpUser">Usuario WP</label>
          <input id="wpUser" v-model="form.wp_username" type="text" />
        </div>
        <div>
          <label for="wpPass">Contraseña WP</label>
          <input id="wpPass" v-model="form.wp_password" type="password" />
        </div>
      </div>
      <div v-if="form.auth_method === 'cookies'">
        <label for="cookiesFile">Ruta al archivo de cookies</label>
        <input id="cookiesFile" v-model="form.cookies_file" type="text" placeholder="/ruta/a/cookies.txt" />
      </div>

      <!-- Advanced -->
      <h3 style="margin:1rem 0 0.5rem;font-size:0.95rem">Opciones avanzadas</h3>
      <div class="checkbox-row">
        <input id="playwright" v-model="form.use_playwright" type="checkbox" />
        <label for="playwright">Renderizado JS (Playwright)</label>
      </div>
      <div class="checkbox-row">
        <input id="optimize" v-model="form.optimize_images" type="checkbox" />
        <label for="optimize">Optimizar imágenes</label>
      </div>
      <div v-if="form.optimize_images" class="form-grid" style="margin-top:0.5rem">
        <div>
          <label for="quality">Calidad (1-100)</label>
          <input id="quality" v-model.number="form.image_quality" type="number" min="1" max="100" />
        </div>
        <div class="checkbox-row" style="align-self:end;margin-bottom:0.75rem">
          <input id="webp" v-model="form.convert_to_webp" type="checkbox" />
          <label for="webp">Convertir a WebP</label>
        </div>
      </div>

      <!-- Upload -->
      <h3 style="margin:1rem 0 0.5rem;font-size:0.95rem">Subida (opcional)</h3>
      <label for="uploadTo">Destino</label>
      <select id="uploadTo" v-model="form.upload_to">
        <option :value="null">Ninguno</option>
        <option value="git">Git</option>
        <option value="s3">Amazon S3</option>
        <option value="gcs">Google Cloud Storage</option>
        <option value="azure">Azure Blob Storage</option>
      </select>

      <!-- Git config -->
      <div v-if="form.upload_to === 'git'" class="form-grid">
        <div>
          <label>Repo URL</label>
          <input v-model="uploadFields.repo_url" type="text" placeholder="https://github.com/user/repo.git" />
        </div>
        <div>
          <label>Branch</label>
          <input v-model="uploadFields.branch" type="text" placeholder="main" />
        </div>
      </div>
      <!-- S3 config -->
      <div v-if="form.upload_to === 's3'" class="form-grid">
        <div>
          <label>Bucket</label>
          <input v-model="uploadFields.bucket" type="text" />
        </div>
        <div>
          <label>Prefix</label>
          <input v-model="uploadFields.prefix" type="text" />
        </div>
        <div>
          <label>Region</label>
          <input v-model="uploadFields.region" type="text" placeholder="us-east-1" />
        </div>
      </div>
      <!-- GCS config -->
      <div v-if="form.upload_to === 'gcs'" class="form-grid">
        <div>
          <label>Bucket</label>
          <input v-model="uploadFields.bucket" type="text" />
        </div>
        <div>
          <label>Prefix</label>
          <input v-model="uploadFields.prefix" type="text" />
        </div>
      </div>
      <!-- Azure config -->
      <div v-if="form.upload_to === 'azure'" class="form-grid">
        <div>
          <label>Container</label>
          <input v-model="uploadFields.container" type="text" />
        </div>
        <div>
          <label>Connection String</label>
          <input v-model="uploadFields.connection_string" type="text" />
        </div>
      </div>

      <div style="margin-top:1.25rem">
        <button type="submit" class="btn btn-primary" :disabled="submitting">
          {{ submitting ? 'Iniciando…' : 'Iniciar Scrape' }}
        </button>
      </div>

      <p v-if="error" style="color:var(--danger);margin-top:0.75rem">{{ error }}</p>
    </form>
  </div>
</template>

<script setup>
import { ref, reactive, watch } from 'vue'
import { useRouter } from 'vue-router'
import { startScrape } from '../api'

const router = useRouter()

const form = reactive({
  url: '',
  max_depth: 0,
  concurrency: 1,
  delay: 1.0,
  new_domain: '',
  use_relative_paths: true,
  download_images: true,
  download_css: true,
  download_js: true,
  download_fonts: true,
  auth_method: null,
  wp_username: '',
  wp_password: '',
  cookies_file: '',
  use_playwright: false,
  optimize_images: false,
  image_quality: 85,
  convert_to_webp: false,
  upload_to: null,
})

const uploadFields = reactive({
  repo_url: '',
  branch: 'main',
  bucket: '',
  prefix: '',
  region: 'us-east-1',
  container: '',
  connection_string: '',
})

const submitting = ref(false)
const error = ref('')

async function submit() {
  error.value = ''
  submitting.value = true

  const payload = { ...form }

  // Clean optional fields
  if (!payload.new_domain) delete payload.new_domain
  if (!payload.auth_method) {
    delete payload.auth_method
    delete payload.wp_username
    delete payload.wp_password
    delete payload.cookies_file
  }

  // Build upload_config
  if (payload.upload_to) {
    const cfg = {}
    if (payload.upload_to === 'git') {
      cfg.repo_url = uploadFields.repo_url
      cfg.branch = uploadFields.branch || 'main'
    } else if (payload.upload_to === 's3') {
      cfg.bucket = uploadFields.bucket
      cfg.prefix = uploadFields.prefix
      cfg.region = uploadFields.region || 'us-east-1'
    } else if (payload.upload_to === 'gcs') {
      cfg.bucket = uploadFields.bucket
      cfg.prefix = uploadFields.prefix
    } else if (payload.upload_to === 'azure') {
      cfg.container = uploadFields.container
      cfg.connection_string = uploadFields.connection_string
    }
    payload.upload_config = cfg
  }

  try {
    const { data } = await startScrape(payload)
    router.push(`/job/${data.id}`)
  } catch (e) {
    error.value = e.response?.data?.detail || e.message
  } finally {
    submitting.value = false
  }
}
</script>
