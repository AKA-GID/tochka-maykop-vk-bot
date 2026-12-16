import { useEffect, useRef } from 'react'

// A fixed drawing surface keeps the skyline in proportion as the header crops it.
function paint(ctx: CanvasRenderingContext2D) {
  const pine = '#14554e'
  const grove = '#388477'
  const snow = '#fffff4'
  const gold = '#ffb452'
  function shape(color: string, path: string) {
    ctx.fillStyle = color
    ctx.fill(new Path2D(path))
  }
  function disk(color: string, x: number, y: number, radius: number) {
    ctx.beginPath()
    ctx.arc(x, y, radius, 0, Math.PI * 2)
    ctx.fillStyle = color
    ctx.fill()
  }

  disk(gold, 523, 53, 38)
  shape('#d2e8de', 'M0 113L104 83 145 87 224 54 248 63 289 44 380 73 465 54 540 73 618 41 644 48 697 29 759 59 792 52 900 89 952 84 1080 114Z')
  shape('#95c8bc', 'M0 115L168 94 231 75 270 78 326 50 350 57 411 16 441 36 454 32 527 75 565 63 604 70 659 48 682 55 723 38 809 79 844 70 917 92 1080 115Z')
  shape(snow, 'M351 57L411 16 441 36 454 32 487 52 454 41 466 53 425 34 435 47 410 29 390 51 394 38Z M680 56L723 38 758 55 730 48 737 55 717 46Z')
  shape('#60a79b', 'M0 114L119 108 218 83 283 91 328 69 356 74 401 53 474 80 516 72 578 85 654 62 689 69 748 54 838 88 864 82 1000 114Z')
  shape(grove, 'M0 114Q160 102 240 94T370 86L425 73 534 97 605 84 680 89 792 72 890 102 1080 114Z')
  // The dome and four slender minarets of the cathedral mosque.
  ctx.fillStyle = '#e0eddf'
  ctx.fillRect(583, 65, 64, 34)
  disk(pine, 615, 66, 24)
  shape('#217569', 'M615 42Q590 56 602 67H633Q633 51 615 42')
  shape('#fff6df', 'M587 66H643V96H587Z')
  for (const x of [574, 588, 642, 656]) {
    const top = x === 574 || x === 656 ? 29 : 38
    ctx.fillStyle = snow
    ctx.fillRect(x - 3, top + 11, 6, 79 - top)
    shape(pine, `M${x} ${top - 6}l4 18h-8Z`)
    ctx.fillStyle = pine
    ctx.fillRect(x - 5, top + 17, 10, 3)
  }
  for (let x = 596; x <= 635; x += 9) {
    shape(grove, `M${x} 85v-10q3 -8 6 0v10Z`)
  }
  shape(gold, 'M614 44V35H616V44Z')
  disk(gold, 615, 35, 2)
  for (const x of [364, 389, 407, 436, 461, 482, 664, 690, 713, 738]) {
    const y = 81 + (x % 8)
    shape('#fff4da', `M${x} ${y}h19v14h-19Z`)
    shape('#c66c42', `M${x - 3} ${y}l12 -8 13 8Z`)
    ctx.fillStyle = pine
    ctx.fillRect(x + 5, y + 3, 4, 6)
  }
  for (let x = 142; x < 930; x += 7) {
    const y = 98 + 6 * Math.sin(x / 39) + 3 * Math.sin(x * 13)
    if (x < 501 || x > 553) disk(pine, x, y, 5 + x % 6)
  }
  shape(pine, 'M0 114L196 98 363 94 525 101 640 96 783 94 899 103 1080 114Z')
  shape('#9edbd0', 'M503 91Q594 88 546 98T612 114H412Q430 105 505 101T503 91')
  for (const x of [214, 249, 265, 300, 322, 345, 756, 778, 803, 829, 849, 878]) {
    const height = 20 + x % 33
    shape(pine, `M${x} ${103 - height}l10 ${height}h-20Z`)
  }
  shape(pine, 'M461 19q8 -1 11 4q4 -7 12 -6q-8 2 -12 10q-4 -6 -11 -8 M489 12q5 -1 8 3q4 -5 9 -4q-5 1 -9 7Z')
  ctx.globalCompositeOperation = 'destination-in'
  const fade = ctx.createLinearGradient(0, 0, 1080, 0)
  fade.addColorStop(0, 'transparent')
  fade.addColorStop(.24, 'black')
  fade.addColorStop(.78, 'black')
  fade.addColorStop(1, 'transparent')
  ctx.fillStyle = fade
  ctx.fillRect(0, 0, 1080, 114)
}

export default function Panorama() {
  const canvas = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const context = canvas.current?.getContext('2d')
    if (!context) return
    context.save()
    context.clearRect(0, 0, 2160, 228)
    context.scale(2, 2)
    paint(context)
    context.restore()
  }, [])
  return <canvas className="panorama" ref={canvas} width="2160" height="228" aria-hidden="true" />
}
