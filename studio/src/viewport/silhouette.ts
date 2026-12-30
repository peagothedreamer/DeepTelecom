import * as THREE from 'three'

/** Render just the chosen models into a two-channel selection mask. The
 * one-pixel contour follows actual projected geometry, even on a lattice mast.
 * The city colour buffer is left alone, so this pass never blurs the model. */
export class Silhouettes {
  private target = new THREE.WebGLRenderTarget(1, 1, {
    samples: 4,
    minFilter: THREE.NearestFilter,
    magFilter: THREE.NearestFilter,
  })
  private shapes = new THREE.Scene()
  private blit = new THREE.Scene()
  private size = new THREE.Vector2()
  private clearColor = new THREE.Color()
  private crop = new THREE.Matrix4()
  private camera = new THREE.Camera()
  private selection = new THREE.Box3()
  private bounds = new THREE.Box3()
  private eye = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1)
  private masks = [0xff0000, 0x00ff00].map((color) => {
    const mesh = new THREE.Mesh(undefined, new THREE.MeshBasicMaterial({ color, side: THREE.DoubleSide }))
    mesh.matrixAutoUpdate = false
    mesh.frustumCulled = false
    this.shapes.add(mesh)
    return mesh
  })
  private screen = new THREE.Mesh(
    new THREE.PlaneGeometry(2, 2),
    new THREE.ShaderMaterial({
      uniforms: {
        rect: { value: new THREE.Vector4() },
        ids: { value: this.target.texture },
        pixel: { value: new THREE.Vector2() },
        orange: { value: new THREE.Color(0xff9025) },
        pale: { value: new THREE.Color(0xdbe2e5) },
      },
      transparent: true,
      depthTest: false,
      depthWrite: false,
      vertexShader:
        'uniform vec4 rect; varying vec2 vUv; void main(){vUv=uv; gl_Position=vec4((rect.xy+uv*rect.zw)*2.-1.,0.,1.);}',
      fragmentShader: [
        'uniform sampler2D ids;',
        'uniform vec2 pixel;',
        'uniform vec3 orange, pale;',
        'varying vec2 vUv;',
        'void main(){',
        '  vec2 center = texture2D(ids,vUv).rg;',
        '  vec2 hi = center;',
        '  for(int x=-1;x<=1;x++) for(int y=-1;y<=1;y++){',
        '    vec2 sampleUv = vUv + vec2(float(x),float(y))*pixel;',
        '    hi=max(hi,texture2D(ids,sampleUv).rg);',
        '  }',
        '  vec2 border=max(hi-center,vec2(0.0));',
        '  float alpha = max(border.r,0.48*border.g+0.055*center.g);',
        '  if(alpha < 0.01) discard;',
        '  gl_FragColor=vec4(border.r>0.01 ? orange : pale,alpha);',
        '  #include <colorspace_fragment>',
        '}',
      ].join('\n'),
    }),
  )

  constructor() {
    this.blit.add(this.screen)
    this.camera.matrixWorldAutoUpdate = false
  }

  draw(renderer: THREE.WebGLRenderer, camera: THREE.Camera, selected?: THREE.Mesh, hovered?: THREE.Mesh) {
    if (!selected && !hovered) return
    renderer.getDrawingBufferSize(this.size)
    this.selection.makeEmpty()
    for (let i = 0; i < this.masks.length; i++) {
      const proxy = this.masks[i],
        source = i === 0 ? selected : hovered
      proxy.visible = !!source
      if (!source) continue
      proxy.geometry = source.geometry
      proxy.matrix.copy(source.matrixWorld)
      proxy.matrixWorldNeedsUpdate = true
      if (!proxy.geometry.boundingBox) proxy.geometry.computeBoundingBox()
      this.crop.multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse).multiply(proxy.matrix)
      this.selection.union(this.bounds.copy(proxy.geometry.boundingBox!).applyMatrix4(this.crop))
    }

    // Only the projected models (plus an outline pixel and a guard band)
    // need a mask. Quantised target dimensions avoid resizing while moving.
    const { min, max } = this.selection
    const { x: width, y: height } = this.size
    const pixel = Math.max(1, Math.round(renderer.getPixelRatio()))
    const pad = pixel + 2
    const x = Math.floor(((Math.max(-1, min.x) + 1) * width) / 2) - pad
    const y = Math.floor(((Math.max(-1, min.y) + 1) * height) / 2) - pad
    const w = Math.ceil(((Math.min(1, max.x) + 1) * width) / 2) + pad - x
    const h = Math.ceil(((Math.min(1, max.y) + 1) * height) / 2) + pad - y
    if (w <= 0 || h <= 0) return
    const tw = Math.min(width, THREE.MathUtils.ceilPowerOfTwo(w))
    const th = Math.min(height, THREE.MathUtils.ceilPowerOfTwo(h))
    this.target.setSize(tw, th)
    const left = THREE.MathUtils.clamp(x, 0, width - tw) / width
    const bottom = THREE.MathUtils.clamp(y, 0, height - th) / height
    const u = tw / width,
      v = th / height
    this.screen.material.uniforms.rect.value.set(left, bottom, u, v)
    this.screen.material.uniforms.pixel.value.set(pixel / tw, pixel / th)
    this.crop.set(
      1 / u,
      0,
      0,
      (1 - 2 * left - u) / u,
      0,
      1 / v,
      0,
      (1 - 2 * bottom - v) / v,
      0,
      0,
      1,
      0,
      0,
      0,
      0,
      1,
    )
    this.camera.projectionMatrix.multiplyMatrices(this.crop, camera.projectionMatrix)
    this.camera.matrixWorld.copy(camera.matrixWorld)
    this.camera.matrixWorldInverse.copy(camera.matrixWorldInverse)
    const previous = renderer.getRenderTarget()
    const alpha = renderer.getClearAlpha()
    renderer.getClearColor(this.clearColor)
    renderer.setRenderTarget(this.target)
    renderer.setClearColor(0, 0)
    renderer.render(this.shapes, this.camera)
    renderer.setRenderTarget(previous)
    renderer.setClearColor(this.clearColor, alpha)
    const auto = renderer.autoClear
    renderer.autoClear = false
    renderer.render(this.blit, this.eye)
    renderer.autoClear = auto
  }

  dispose() {
    this.target.dispose()
    this.masks.forEach((proxy) => proxy.material.dispose())
    this.screen.geometry.dispose()
    this.screen.material.dispose()
  }
}
