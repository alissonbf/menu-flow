import { RequestError } from '../shared/http'

const MAX_SIDE = 1200

/** Reduz a foto e a regrava em JPEG, o que também remove o local onde foi tirada. */
export async function preparePhoto(file: File): Promise<Blob> {
  const image = await createImageBitmap(file).catch(() => {
    throw new RequestError(0, 'Não foi possível abrir a foto. Use uma imagem JPEG, PNG ou WebP.')
  })
  const scale = Math.min(1, MAX_SIDE / Math.max(image.width, image.height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(image.width * scale))
  canvas.height = Math.max(1, Math.round(image.height * scale))
  const context = canvas.getContext('2d')!
  context.fillStyle = '#fff'
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.drawImage(image, 0, 0, canvas.width, canvas.height)
  image.close()
  const photo = await new Promise<Blob | null>((done) => canvas.toBlob(done, 'image/jpeg', 0.82))
  if (!photo) throw new RequestError(0, 'Não foi possível preparar a foto. Tente outra imagem.')
  return photo
}
