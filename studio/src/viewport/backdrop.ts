import * as THREE from 'three'

/** Cache the static streets, buildings, shadows, grid and coverage in display
 * space. Reuse the same camera depth for equipment and rays so a reflection
 * still disappears behind the exact roof or wall that occludes it. */
export class Backdrop {
  private size = new THREE.Vector2()
  private view = new THREE.Matrix4()
  private projection = new THREE.Matrix4()
  private dirty = true
  private needsDepth = true
  private depthMaterial = new THREE.MeshDepthMaterial({ colorWrite: false })
  private depth = new THREE.WebGLRenderTarget(1, 1, {
    depthTexture: new THREE.DepthTexture(1, 1, THREE.UnsignedIntType),
  })
  private pixels = new THREE.FramebufferTexture(1, 1)
  private eye = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1)
  private screen = new THREE.Scene()
  private quad = new THREE.Mesh(
    new THREE.PlaneGeometry(2, 2),
    new THREE.ShaderMaterial({
      uniforms: {
        colorMap: { value: this.pixels },
        depthMap: { value: this.depth.depthTexture },
      },
      depthFunc: THREE.AlwaysDepth,
      blending: THREE.NoBlending,
      vertexShader: 'varying vec2 vUv; void main(){vUv=uv; gl_Position=vec4(position.xy,0.,1.);}',
      fragmentShader: [
        'varying vec2 vUv;',
        'uniform sampler2D colorMap, depthMap;',
        'void main(){',
        '  gl_FragColor=texture2D(colorMap,vUv);',
        '  gl_FragDepth=texture2D(depthMap,vUv).r;',
        '}',
      ].join('\n'),
    }),
  )

  constructor() {
    this.screen.add(this.quad)
  }
  invalidate() {
    this.dirty = true
  }

  draw(renderer: THREE.WebGLRenderer, scene: THREE.Scene, camera: THREE.Camera, doubleSided = false) {
    const { x: w, y: h } = renderer.getDrawingBufferSize(this.size)
    if (w !== this.depth.width || h !== this.depth.height) {
      this.depth.setSize(w, h)
      this.pixels.dispose()
      this.pixels = new THREE.FramebufferTexture(w, h)
      this.quad.material.uniforms.colorMap.value = this.pixels
      this.dirty = true
    }
    if (
      this.dirty ||
      !this.view.equals(camera.matrixWorldInverse) ||
      !this.projection.equals(camera.projectionMatrix)
    ) {
      renderer.render(scene, camera)
      // Copy the resolved, antialiased display pixels. A linear intermediate
      // would change how the translucent power map blends with the streets.
      renderer.copyFramebufferToTexture(this.pixels)
      this.view.copy(camera.matrixWorldInverse)
      this.projection.copy(camera.projectionMatrix)
      this.dirty = false
      this.needsDepth = true
      return
    }
    if (this.needsDepth) {
      // Only build the depth cache on the second draw from one view. Orbiting
      // never pays for it. Layer 1 contains opaque district geometry only.
      const previous = camera.layers.mask
      camera.layers.set(1)
      this.depthMaterial.side = doubleSided ? THREE.DoubleSide : THREE.FrontSide
      scene.overrideMaterial = this.depthMaterial
      renderer.setRenderTarget(this.depth)
      renderer.render(scene, camera)
      renderer.setRenderTarget(null)
      scene.overrideMaterial = null
      camera.layers.mask = previous
      this.needsDepth = false
    }
    renderer.render(this.screen, this.eye)
  }
  dispose() {
    this.pixels.dispose()
    this.depth.dispose()
    this.depthMaterial.dispose()
    this.quad.material.dispose()
    this.quad.geometry.dispose()
  }
}
