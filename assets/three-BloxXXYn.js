import{c as Ma,N as Nt,S as ti,C as Ze,F as Vr,V as Ce,R as Ta,a as ot,w as ni,M as tn,W as Ri,b as nn,d as rt,L as ln,H as Un,U as Yt,D as Ut,B as At,e as un,f as yn,p as xa,E as Aa,g as Ye,P as bn,A as Ra,h as Hn,i as yt,j as wn,k as hi,l as pn,m as hn,n as zr,o as ba,q as Zt,r as Dn,s as Ca,t as Pa,u as sn,O as wa,v as Da,x as La,y as Ua,z as ya,G as Ia,I as Na,J as Oa,K as Fa,Q as Ba,T as Ha,X as Ga,Y as Va,Z as za,_ as ka,$ as Wa,a0 as Xa,a1 as Ya,a2 as Gn,a3 as jt,a4 as vn,a5 as Ka,a6 as fn,a7 as qa,a8 as Za,a9 as ja,aa as $a,ab as kr,ac as Qa,ad as Ja,ae as eo,af as Wr,ag as Be,ah as to,ai as no,aj as io,ak as Ot,al as In,am as dn,an as It,ao as Xr,ap as Wt,aq as Dt,ar as Ln,as as Yr,at as Kr,au as qr,av as Zr,aw as ro,ax as ao,ay as oo,az as so,aA as jr,aB as kt,aC as lo,aD as co,aE as fo,aF as $r,aG as uo,aH as Qr,aI as Jr,aJ as Vn,aK as zn,aL as kn,aM as Wn,aN as qe,aO as bi,aP as Ci,aQ as Pi,aR as wi,aS as Di,aT as Li,aU as Ui,aV as yi,aW as Ii,aX as Ni,aY as Oi,aZ as Fi,a_ as Bi,a$ as Hi,b0 as Gi,b1 as Vi,b2 as zi,b3 as ki,b4 as Wi,b5 as Xi,b6 as Yi,b7 as Ki,b8 as qi,b9 as Zi,ba as ji,bb as $i,bc as Qi,bd as Ji,be as ii,bf as ri,bg as ai,bh as oi,bi as si,bj as li,bk as ci,bl as po,bm as er,bn as ho,bo as Cn,bp as mo,bq as tr,br as nr,bs as ir,bt as fi,bu as di,bv as _o,bw as ea,bx as mi,by as Nn,bz as go,bA as vo,bB as ta,bC as na,bD as rr,bE as ia,bF as vt,bG as ar,bH as ra,bI as mn,bJ as rn,bK as So,bL as Eo,bM as Mo,bN as To,bO as xo,bP as or,bQ as Ao,bR as Ro,bS as bo,bT as Co,bU as Po,bV as wo,bW as Do,bX as Lo,bY as Uo,bZ as yo,b_ as Io,b$ as No,c0 as Oo,c1 as Fo,c2 as Bo,c3 as Ho,c4 as Go,c5 as Vo,c6 as zo,c7 as en,c8 as $t,c9 as sr,ca as lr,cb as ko,cc as aa,cd as Wo,ce as Lt,cf as ui,cg as Qt,ch as Xo,ci as _i,cj as oa,ck as Yo,cl as Ko,cm as qo}from"./three-core-C7SZLWEY.js";function sa(){let e=null,n=!1,t=null,i=null;function a(o,d){t(o,d),i=e.requestAnimationFrame(a)}return{start:function(){n!==!0&&t!==null&&(i=e.requestAnimationFrame(a),n=!0)},stop:function(){e.cancelAnimationFrame(i),n=!1},setAnimationLoop:function(o){t=o},setContext:function(o){e=o}}}function Zo(e){const n=new WeakMap;function t(f,b){const M=f.array,T=f.usage,v=M.byteLength,E=e.createBuffer();e.bindBuffer(b,E),e.bufferData(b,M,T),f.onUploadCallback();let x;if(M instanceof Float32Array)x=e.FLOAT;else if(typeof Float16Array<"u"&&M instanceof Float16Array)x=e.HALF_FLOAT;else if(M instanceof Uint16Array)f.isFloat16BufferAttribute?x=e.HALF_FLOAT:x=e.UNSIGNED_SHORT;else if(M instanceof Int16Array)x=e.SHORT;else if(M instanceof Uint32Array)x=e.UNSIGNED_INT;else if(M instanceof Int32Array)x=e.INT;else if(M instanceof Int8Array)x=e.BYTE;else if(M instanceof Uint8Array)x=e.UNSIGNED_BYTE;else if(M instanceof Uint8ClampedArray)x=e.UNSIGNED_BYTE;else throw new Error("THREE.WebGLAttributes: Unsupported buffer data format: "+M);return{buffer:E,type:x,bytesPerElement:M.BYTES_PER_ELEMENT,version:f.version,size:v}}function i(f,b,M){const T=b.array,v=b.updateRanges;if(e.bindBuffer(M,f),v.length===0)e.bufferSubData(M,0,T);else{v.sort((x,N)=>x.start-N.start);let E=0;for(let x=1;x<v.length;x++){const N=v[E],U=v[x];U.start<=N.start+N.count+1?N.count=Math.max(N.count,U.start+U.count-N.start):(++E,v[E]=U)}v.length=E+1;for(let x=0,N=v.length;x<N;x++){const U=v[x];e.bufferSubData(M,U.start*T.BYTES_PER_ELEMENT,T,U.start,U.count)}b.clearUpdateRanges()}b.onUploadCallback()}function a(f){return f.isInterleavedBufferAttribute&&(f=f.data),n.get(f)}function o(f){f.isInterleavedBufferAttribute&&(f=f.data);const b=n.get(f);b&&(e.deleteBuffer(b.buffer),n.delete(f))}function d(f,b){if(f.isInterleavedBufferAttribute&&(f=f.data),f.isGLBufferAttribute){const T=n.get(f);(!T||T.version<f.version)&&n.set(f,{buffer:f.buffer,type:f.type,bytesPerElement:f.elementSize,version:f.version});return}const M=n.get(f);if(M===void 0)n.set(f,t(f,b));else if(M.version<f.version){if(M.size!==f.array.byteLength)throw new Error("THREE.WebGLAttributes: The size of the buffer attribute's array buffer does not match the original size. Resizing buffer attributes is not supported.");i(M.buffer,f,b),M.version=f.version}}return{get:a,remove:o,update:d}}var jo=`#ifdef USE_ALPHAHASH
	if ( diffuseColor.a < getAlphaHashThreshold( vPosition ) ) discard;
#endif`,$o=`#ifdef USE_ALPHAHASH
	const float ALPHA_HASH_SCALE = 0.05;
	float hash2D( vec2 value ) {
		return fract( 1.0e4 * sin( 17.0 * value.x + 0.1 * value.y ) * ( 0.1 + abs( sin( 13.0 * value.y + value.x ) ) ) );
	}
	float hash3D( vec3 value ) {
		return hash2D( vec2( hash2D( value.xy ), value.z ) );
	}
	float getAlphaHashThreshold( vec3 position ) {
		float maxDeriv = max(
			length( dFdx( position.xyz ) ),
			length( dFdy( position.xyz ) )
		);
		float pixScale = 1.0 / ( ALPHA_HASH_SCALE * maxDeriv );
		vec2 pixScales = vec2(
			exp2( floor( log2( pixScale ) ) ),
			exp2( ceil( log2( pixScale ) ) )
		);
		vec2 alpha = vec2(
			hash3D( floor( pixScales.x * position.xyz ) ),
			hash3D( floor( pixScales.y * position.xyz ) )
		);
		float lerpFactor = fract( log2( pixScale ) );
		float x = ( 1.0 - lerpFactor ) * alpha.x + lerpFactor * alpha.y;
		float a = min( lerpFactor, 1.0 - lerpFactor );
		vec3 cases = vec3(
			x * x / ( 2.0 * a * ( 1.0 - a ) ),
			( x - 0.5 * a ) / ( 1.0 - a ),
			1.0 - ( ( 1.0 - x ) * ( 1.0 - x ) / ( 2.0 * a * ( 1.0 - a ) ) )
		);
		float threshold = ( x < ( 1.0 - a ) )
			? ( ( x < a ) ? cases.x : cases.y )
			: cases.z;
		return clamp( threshold , 1.0e-6, 1.0 );
	}
#endif`,Qo=`#ifdef USE_ALPHAMAP
	diffuseColor.a *= texture2D( alphaMap, vAlphaMapUv ).g;
#endif`,Jo=`#ifdef USE_ALPHAMAP
	uniform sampler2D alphaMap;
#endif`,es=`#ifdef USE_ALPHATEST
	#ifdef ALPHA_TO_COVERAGE
	diffuseColor.a = smoothstep( alphaTest, alphaTest + fwidth( diffuseColor.a ), diffuseColor.a );
	if ( diffuseColor.a == 0.0 ) discard;
	#else
	if ( diffuseColor.a < alphaTest ) discard;
	#endif
#endif`,ts=`#ifdef USE_ALPHATEST
	uniform float alphaTest;
#endif`,ns=`#ifdef USE_AOMAP
	float ambientOcclusion = ( texture2D( aoMap, vAoMapUv ).r - 1.0 ) * aoMapIntensity + 1.0;
	reflectedLight.indirectDiffuse *= ambientOcclusion;
	#if defined( USE_CLEARCOAT ) 
		clearcoatSpecularIndirect *= ambientOcclusion;
	#endif
	#if defined( USE_SHEEN ) 
		sheenSpecularIndirect *= ambientOcclusion;
	#endif
	#if defined( USE_ENVMAP ) && defined( STANDARD )
		float dotNV = saturate( dot( geometryNormal, geometryViewDir ) );
		reflectedLight.indirectSpecular *= computeSpecularOcclusion( dotNV, ambientOcclusion, material.roughness );
	#endif
#endif`,is=`#ifdef USE_AOMAP
	uniform sampler2D aoMap;
	uniform float aoMapIntensity;
#endif`,rs=`#ifdef USE_BATCHING
	#if ! defined( GL_ANGLE_multi_draw )
	#define gl_DrawID _gl_DrawID
	uniform int _gl_DrawID;
	#endif
	uniform highp sampler2D batchingTexture;
	uniform highp usampler2D batchingIdTexture;
	mat4 getBatchingMatrix( const in float i ) {
		int size = textureSize( batchingTexture, 0 ).x;
		int j = int( i ) * 4;
		int x = j % size;
		int y = j / size;
		vec4 v1 = texelFetch( batchingTexture, ivec2( x, y ), 0 );
		vec4 v2 = texelFetch( batchingTexture, ivec2( x + 1, y ), 0 );
		vec4 v3 = texelFetch( batchingTexture, ivec2( x + 2, y ), 0 );
		vec4 v4 = texelFetch( batchingTexture, ivec2( x + 3, y ), 0 );
		return mat4( v1, v2, v3, v4 );
	}
	float getIndirectIndex( const in int i ) {
		int size = textureSize( batchingIdTexture, 0 ).x;
		int x = i % size;
		int y = i / size;
		return float( texelFetch( batchingIdTexture, ivec2( x, y ), 0 ).r );
	}
#endif
#ifdef USE_BATCHING_COLOR
	uniform sampler2D batchingColorTexture;
	vec3 getBatchingColor( const in float i ) {
		int size = textureSize( batchingColorTexture, 0 ).x;
		int j = int( i );
		int x = j % size;
		int y = j / size;
		return texelFetch( batchingColorTexture, ivec2( x, y ), 0 ).rgb;
	}
#endif`,as=`#ifdef USE_BATCHING
	mat4 batchingMatrix = getBatchingMatrix( getIndirectIndex( gl_DrawID ) );
#endif`,os=`vec3 transformed = vec3( position );
#ifdef USE_ALPHAHASH
	vPosition = vec3( position );
#endif`,ss=`vec3 objectNormal = vec3( normal );
#ifdef USE_TANGENT
	vec3 objectTangent = vec3( tangent.xyz );
#endif`,ls=`float G_BlinnPhong_Implicit( ) {
	return 0.25;
}
float D_BlinnPhong( const in float shininess, const in float dotNH ) {
	return RECIPROCAL_PI * ( shininess * 0.5 + 1.0 ) * pow( dotNH, shininess );
}
vec3 BRDF_BlinnPhong( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in vec3 specularColor, const in float shininess ) {
	vec3 halfDir = normalize( lightDir + viewDir );
	float dotNH = saturate( dot( normal, halfDir ) );
	float dotVH = saturate( dot( viewDir, halfDir ) );
	vec3 F = F_Schlick( specularColor, 1.0, dotVH );
	float G = G_BlinnPhong_Implicit( );
	float D = D_BlinnPhong( shininess, dotNH );
	return F * ( G * D );
} // validated`,cs=`#ifdef USE_IRIDESCENCE
	const mat3 XYZ_TO_REC709 = mat3(
		 3.2404542, -0.9692660,  0.0556434,
		-1.5371385,  1.8760108, -0.2040259,
		-0.4985314,  0.0415560,  1.0572252
	);
	vec3 Fresnel0ToIor( vec3 fresnel0 ) {
		vec3 sqrtF0 = sqrt( fresnel0 );
		return ( vec3( 1.0 ) + sqrtF0 ) / ( vec3( 1.0 ) - sqrtF0 );
	}
	vec3 IorToFresnel0( vec3 transmittedIor, float incidentIor ) {
		return pow2( ( transmittedIor - vec3( incidentIor ) ) / ( transmittedIor + vec3( incidentIor ) ) );
	}
	float IorToFresnel0( float transmittedIor, float incidentIor ) {
		return pow2( ( transmittedIor - incidentIor ) / ( transmittedIor + incidentIor ));
	}
	vec3 evalSensitivity( float OPD, vec3 shift ) {
		float phase = 2.0 * PI * OPD * 1.0e-9;
		vec3 val = vec3( 5.4856e-13, 4.4201e-13, 5.2481e-13 );
		vec3 pos = vec3( 1.6810e+06, 1.7953e+06, 2.2084e+06 );
		vec3 var = vec3( 4.3278e+09, 9.3046e+09, 6.6121e+09 );
		vec3 xyz = val * sqrt( 2.0 * PI * var ) * cos( pos * phase + shift ) * exp( - pow2( phase ) * var );
		xyz.x += 9.7470e-14 * sqrt( 2.0 * PI * 4.5282e+09 ) * cos( 2.2399e+06 * phase + shift[ 0 ] ) * exp( - 4.5282e+09 * pow2( phase ) );
		xyz /= 1.0685e-7;
		vec3 rgb = XYZ_TO_REC709 * xyz;
		return rgb;
	}
	vec3 evalIridescence( float outsideIOR, float eta2, float cosTheta1, float thinFilmThickness, vec3 baseF0 ) {
		vec3 I;
		float iridescenceIOR = mix( outsideIOR, eta2, smoothstep( 0.0, 0.03, thinFilmThickness ) );
		float sinTheta2Sq = pow2( outsideIOR / iridescenceIOR ) * ( 1.0 - pow2( cosTheta1 ) );
		float cosTheta2Sq = 1.0 - sinTheta2Sq;
		if ( cosTheta2Sq < 0.0 ) {
			return vec3( 1.0 );
		}
		float cosTheta2 = sqrt( cosTheta2Sq );
		float R0 = IorToFresnel0( iridescenceIOR, outsideIOR );
		float R12 = F_Schlick( R0, 1.0, cosTheta1 );
		float T121 = 1.0 - R12;
		float phi12 = 0.0;
		if ( iridescenceIOR < outsideIOR ) phi12 = PI;
		float phi21 = PI - phi12;
		vec3 baseIOR = Fresnel0ToIor( clamp( baseF0, 0.0, 0.9999 ) );		vec3 R1 = IorToFresnel0( baseIOR, iridescenceIOR );
		vec3 R23 = F_Schlick( R1, 1.0, cosTheta2 );
		vec3 phi23 = vec3( 0.0 );
		if ( baseIOR[ 0 ] < iridescenceIOR ) phi23[ 0 ] = PI;
		if ( baseIOR[ 1 ] < iridescenceIOR ) phi23[ 1 ] = PI;
		if ( baseIOR[ 2 ] < iridescenceIOR ) phi23[ 2 ] = PI;
		float OPD = 2.0 * iridescenceIOR * thinFilmThickness * cosTheta2;
		vec3 phi = vec3( phi21 ) + phi23;
		vec3 R123 = clamp( R12 * R23, 1e-5, 0.9999 );
		vec3 r123 = sqrt( R123 );
		vec3 Rs = pow2( T121 ) * R23 / ( vec3( 1.0 ) - R123 );
		vec3 C0 = R12 + Rs;
		I = C0;
		vec3 Cm = Rs - T121;
		for ( int m = 1; m <= 2; ++ m ) {
			Cm *= r123;
			vec3 Sm = 2.0 * evalSensitivity( float( m ) * OPD, float( m ) * phi );
			I += Cm * Sm;
		}
		return max( I, vec3( 0.0 ) );
	}
#endif`,fs=`#ifdef USE_BUMPMAP
	uniform sampler2D bumpMap;
	uniform float bumpScale;
	vec2 dHdxy_fwd() {
		vec2 dSTdx = dFdx( vBumpMapUv );
		vec2 dSTdy = dFdy( vBumpMapUv );
		float Hll = bumpScale * texture2D( bumpMap, vBumpMapUv ).x;
		float dBx = bumpScale * texture2D( bumpMap, vBumpMapUv + dSTdx ).x - Hll;
		float dBy = bumpScale * texture2D( bumpMap, vBumpMapUv + dSTdy ).x - Hll;
		return vec2( dBx, dBy );
	}
	vec3 perturbNormalArb( vec3 surf_pos, vec3 surf_norm, vec2 dHdxy, float faceDirection ) {
		vec3 vSigmaX = normalize( dFdx( surf_pos.xyz ) );
		vec3 vSigmaY = normalize( dFdy( surf_pos.xyz ) );
		vec3 vN = surf_norm;
		vec3 R1 = cross( vSigmaY, vN );
		vec3 R2 = cross( vN, vSigmaX );
		float fDet = dot( vSigmaX, R1 ) * faceDirection;
		vec3 vGrad = sign( fDet ) * ( dHdxy.x * R1 + dHdxy.y * R2 );
		return normalize( abs( fDet ) * surf_norm - vGrad );
	}
#endif`,ds=`#if NUM_CLIPPING_PLANES > 0
	vec4 plane;
	#ifdef ALPHA_TO_COVERAGE
		float distanceToPlane, distanceGradient;
		float clipOpacity = 1.0;
		#pragma unroll_loop_start
		for ( int i = 0; i < UNION_CLIPPING_PLANES; i ++ ) {
			plane = clippingPlanes[ i ];
			distanceToPlane = - dot( vClipPosition, plane.xyz ) + plane.w;
			distanceGradient = fwidth( distanceToPlane ) / 2.0;
			clipOpacity *= smoothstep( - distanceGradient, distanceGradient, distanceToPlane );
			if ( clipOpacity == 0.0 ) discard;
		}
		#pragma unroll_loop_end
		#if UNION_CLIPPING_PLANES < NUM_CLIPPING_PLANES
			float unionClipOpacity = 1.0;
			#pragma unroll_loop_start
			for ( int i = UNION_CLIPPING_PLANES; i < NUM_CLIPPING_PLANES; i ++ ) {
				plane = clippingPlanes[ i ];
				distanceToPlane = - dot( vClipPosition, plane.xyz ) + plane.w;
				distanceGradient = fwidth( distanceToPlane ) / 2.0;
				unionClipOpacity *= 1.0 - smoothstep( - distanceGradient, distanceGradient, distanceToPlane );
			}
			#pragma unroll_loop_end
			clipOpacity *= 1.0 - unionClipOpacity;
		#endif
		diffuseColor.a *= clipOpacity;
		if ( diffuseColor.a == 0.0 ) discard;
	#else
		#pragma unroll_loop_start
		for ( int i = 0; i < UNION_CLIPPING_PLANES; i ++ ) {
			plane = clippingPlanes[ i ];
			if ( dot( vClipPosition, plane.xyz ) > plane.w ) discard;
		}
		#pragma unroll_loop_end
		#if UNION_CLIPPING_PLANES < NUM_CLIPPING_PLANES
			bool clipped = true;
			#pragma unroll_loop_start
			for ( int i = UNION_CLIPPING_PLANES; i < NUM_CLIPPING_PLANES; i ++ ) {
				plane = clippingPlanes[ i ];
				clipped = ( dot( vClipPosition, plane.xyz ) > plane.w ) && clipped;
			}
			#pragma unroll_loop_end
			if ( clipped ) discard;
		#endif
	#endif
#endif`,us=`#if NUM_CLIPPING_PLANES > 0
	varying vec3 vClipPosition;
	uniform vec4 clippingPlanes[ NUM_CLIPPING_PLANES ];
#endif`,ps=`#if NUM_CLIPPING_PLANES > 0
	varying vec3 vClipPosition;
#endif`,hs=`#if NUM_CLIPPING_PLANES > 0
	vClipPosition = - mvPosition.xyz;
#endif`,ms=`#if defined( USE_COLOR_ALPHA )
	diffuseColor *= vColor;
#elif defined( USE_COLOR )
	diffuseColor.rgb *= vColor;
#endif`,_s=`#if defined( USE_COLOR_ALPHA )
	varying vec4 vColor;
#elif defined( USE_COLOR )
	varying vec3 vColor;
#endif`,gs=`#if defined( USE_COLOR_ALPHA )
	varying vec4 vColor;
#elif defined( USE_COLOR ) || defined( USE_INSTANCING_COLOR ) || defined( USE_BATCHING_COLOR )
	varying vec3 vColor;
#endif`,vs=`#if defined( USE_COLOR_ALPHA )
	vColor = vec4( 1.0 );
#elif defined( USE_COLOR ) || defined( USE_INSTANCING_COLOR ) || defined( USE_BATCHING_COLOR )
	vColor = vec3( 1.0 );
#endif
#ifdef USE_COLOR
	vColor *= color;
#endif
#ifdef USE_INSTANCING_COLOR
	vColor.xyz *= instanceColor.xyz;
#endif
#ifdef USE_BATCHING_COLOR
	vec3 batchingColor = getBatchingColor( getIndirectIndex( gl_DrawID ) );
	vColor.xyz *= batchingColor.xyz;
#endif`,Ss=`#define PI 3.141592653589793
#define PI2 6.283185307179586
#define PI_HALF 1.5707963267948966
#define RECIPROCAL_PI 0.3183098861837907
#define RECIPROCAL_PI2 0.15915494309189535
#define EPSILON 1e-6
#ifndef saturate
#define saturate( a ) clamp( a, 0.0, 1.0 )
#endif
#define whiteComplement( a ) ( 1.0 - saturate( a ) )
float pow2( const in float x ) { return x*x; }
vec3 pow2( const in vec3 x ) { return x*x; }
float pow3( const in float x ) { return x*x*x; }
float pow4( const in float x ) { float x2 = x*x; return x2*x2; }
float max3( const in vec3 v ) { return max( max( v.x, v.y ), v.z ); }
float average( const in vec3 v ) { return dot( v, vec3( 0.3333333 ) ); }
highp float rand( const in vec2 uv ) {
	const highp float a = 12.9898, b = 78.233, c = 43758.5453;
	highp float dt = dot( uv.xy, vec2( a,b ) ), sn = mod( dt, PI );
	return fract( sin( sn ) * c );
}
#ifdef HIGH_PRECISION
	float precisionSafeLength( vec3 v ) { return length( v ); }
#else
	float precisionSafeLength( vec3 v ) {
		float maxComponent = max3( abs( v ) );
		return length( v / maxComponent ) * maxComponent;
	}
#endif
struct IncidentLight {
	vec3 color;
	vec3 direction;
	bool visible;
};
struct ReflectedLight {
	vec3 directDiffuse;
	vec3 directSpecular;
	vec3 indirectDiffuse;
	vec3 indirectSpecular;
};
#ifdef USE_ALPHAHASH
	varying vec3 vPosition;
#endif
vec3 transformDirection( in vec3 dir, in mat4 matrix ) {
	return normalize( ( matrix * vec4( dir, 0.0 ) ).xyz );
}
vec3 inverseTransformDirection( in vec3 dir, in mat4 matrix ) {
	return normalize( ( vec4( dir, 0.0 ) * matrix ).xyz );
}
mat3 transposeMat3( const in mat3 m ) {
	mat3 tmp;
	tmp[ 0 ] = vec3( m[ 0 ].x, m[ 1 ].x, m[ 2 ].x );
	tmp[ 1 ] = vec3( m[ 0 ].y, m[ 1 ].y, m[ 2 ].y );
	tmp[ 2 ] = vec3( m[ 0 ].z, m[ 1 ].z, m[ 2 ].z );
	return tmp;
}
bool isPerspectiveMatrix( mat4 m ) {
	return m[ 2 ][ 3 ] == - 1.0;
}
vec2 equirectUv( in vec3 dir ) {
	float u = atan( dir.z, dir.x ) * RECIPROCAL_PI2 + 0.5;
	float v = asin( clamp( dir.y, - 1.0, 1.0 ) ) * RECIPROCAL_PI + 0.5;
	return vec2( u, v );
}
vec3 BRDF_Lambert( const in vec3 diffuseColor ) {
	return RECIPROCAL_PI * diffuseColor;
}
vec3 F_Schlick( const in vec3 f0, const in float f90, const in float dotVH ) {
	float fresnel = exp2( ( - 5.55473 * dotVH - 6.98316 ) * dotVH );
	return f0 * ( 1.0 - fresnel ) + ( f90 * fresnel );
}
float F_Schlick( const in float f0, const in float f90, const in float dotVH ) {
	float fresnel = exp2( ( - 5.55473 * dotVH - 6.98316 ) * dotVH );
	return f0 * ( 1.0 - fresnel ) + ( f90 * fresnel );
} // validated`,Es=`#ifdef ENVMAP_TYPE_CUBE_UV
	#define cubeUV_minMipLevel 4.0
	#define cubeUV_minTileSize 16.0
	float getFace( vec3 direction ) {
		vec3 absDirection = abs( direction );
		float face = - 1.0;
		if ( absDirection.x > absDirection.z ) {
			if ( absDirection.x > absDirection.y )
				face = direction.x > 0.0 ? 0.0 : 3.0;
			else
				face = direction.y > 0.0 ? 1.0 : 4.0;
		} else {
			if ( absDirection.z > absDirection.y )
				face = direction.z > 0.0 ? 2.0 : 5.0;
			else
				face = direction.y > 0.0 ? 1.0 : 4.0;
		}
		return face;
	}
	vec2 getUV( vec3 direction, float face ) {
		vec2 uv;
		if ( face == 0.0 ) {
			uv = vec2( direction.z, direction.y ) / abs( direction.x );
		} else if ( face == 1.0 ) {
			uv = vec2( - direction.x, - direction.z ) / abs( direction.y );
		} else if ( face == 2.0 ) {
			uv = vec2( - direction.x, direction.y ) / abs( direction.z );
		} else if ( face == 3.0 ) {
			uv = vec2( - direction.z, direction.y ) / abs( direction.x );
		} else if ( face == 4.0 ) {
			uv = vec2( - direction.x, direction.z ) / abs( direction.y );
		} else {
			uv = vec2( direction.x, direction.y ) / abs( direction.z );
		}
		return 0.5 * ( uv + 1.0 );
	}
	vec3 bilinearCubeUV( sampler2D envMap, vec3 direction, float mipInt ) {
		float face = getFace( direction );
		float filterInt = max( cubeUV_minMipLevel - mipInt, 0.0 );
		mipInt = max( mipInt, cubeUV_minMipLevel );
		float faceSize = exp2( mipInt );
		highp vec2 uv = getUV( direction, face ) * ( faceSize - 2.0 ) + 1.0;
		if ( face > 2.0 ) {
			uv.y += faceSize;
			face -= 3.0;
		}
		uv.x += face * faceSize;
		uv.x += filterInt * 3.0 * cubeUV_minTileSize;
		uv.y += 4.0 * ( exp2( CUBEUV_MAX_MIP ) - faceSize );
		uv.x *= CUBEUV_TEXEL_WIDTH;
		uv.y *= CUBEUV_TEXEL_HEIGHT;
		#ifdef texture2DGradEXT
			return texture2DGradEXT( envMap, uv, vec2( 0.0 ), vec2( 0.0 ) ).rgb;
		#else
			return texture2D( envMap, uv ).rgb;
		#endif
	}
	#define cubeUV_r0 1.0
	#define cubeUV_m0 - 2.0
	#define cubeUV_r1 0.8
	#define cubeUV_m1 - 1.0
	#define cubeUV_r4 0.4
	#define cubeUV_m4 2.0
	#define cubeUV_r5 0.305
	#define cubeUV_m5 3.0
	#define cubeUV_r6 0.21
	#define cubeUV_m6 4.0
	float roughnessToMip( float roughness ) {
		float mip = 0.0;
		if ( roughness >= cubeUV_r1 ) {
			mip = ( cubeUV_r0 - roughness ) * ( cubeUV_m1 - cubeUV_m0 ) / ( cubeUV_r0 - cubeUV_r1 ) + cubeUV_m0;
		} else if ( roughness >= cubeUV_r4 ) {
			mip = ( cubeUV_r1 - roughness ) * ( cubeUV_m4 - cubeUV_m1 ) / ( cubeUV_r1 - cubeUV_r4 ) + cubeUV_m1;
		} else if ( roughness >= cubeUV_r5 ) {
			mip = ( cubeUV_r4 - roughness ) * ( cubeUV_m5 - cubeUV_m4 ) / ( cubeUV_r4 - cubeUV_r5 ) + cubeUV_m4;
		} else if ( roughness >= cubeUV_r6 ) {
			mip = ( cubeUV_r5 - roughness ) * ( cubeUV_m6 - cubeUV_m5 ) / ( cubeUV_r5 - cubeUV_r6 ) + cubeUV_m5;
		} else {
			mip = - 2.0 * log2( 1.16 * roughness );		}
		return mip;
	}
	vec4 textureCubeUV( sampler2D envMap, vec3 sampleDir, float roughness ) {
		float mip = clamp( roughnessToMip( roughness ), cubeUV_m0, CUBEUV_MAX_MIP );
		float mipF = fract( mip );
		float mipInt = floor( mip );
		vec3 color0 = bilinearCubeUV( envMap, sampleDir, mipInt );
		if ( mipF == 0.0 ) {
			return vec4( color0, 1.0 );
		} else {
			vec3 color1 = bilinearCubeUV( envMap, sampleDir, mipInt + 1.0 );
			return vec4( mix( color0, color1, mipF ), 1.0 );
		}
	}
#endif`,Ms=`vec3 transformedNormal = objectNormal;
#ifdef USE_TANGENT
	vec3 transformedTangent = objectTangent;
#endif
#ifdef USE_BATCHING
	mat3 bm = mat3( batchingMatrix );
	transformedNormal /= vec3( dot( bm[ 0 ], bm[ 0 ] ), dot( bm[ 1 ], bm[ 1 ] ), dot( bm[ 2 ], bm[ 2 ] ) );
	transformedNormal = bm * transformedNormal;
	#ifdef USE_TANGENT
		transformedTangent = bm * transformedTangent;
	#endif
#endif
#ifdef USE_INSTANCING
	mat3 im = mat3( instanceMatrix );
	transformedNormal /= vec3( dot( im[ 0 ], im[ 0 ] ), dot( im[ 1 ], im[ 1 ] ), dot( im[ 2 ], im[ 2 ] ) );
	transformedNormal = im * transformedNormal;
	#ifdef USE_TANGENT
		transformedTangent = im * transformedTangent;
	#endif
#endif
transformedNormal = normalMatrix * transformedNormal;
#ifdef FLIP_SIDED
	transformedNormal = - transformedNormal;
#endif
#ifdef USE_TANGENT
	transformedTangent = ( modelViewMatrix * vec4( transformedTangent, 0.0 ) ).xyz;
	#ifdef FLIP_SIDED
		transformedTangent = - transformedTangent;
	#endif
#endif`,Ts=`#ifdef USE_DISPLACEMENTMAP
	uniform sampler2D displacementMap;
	uniform float displacementScale;
	uniform float displacementBias;
#endif`,xs=`#ifdef USE_DISPLACEMENTMAP
	transformed += normalize( objectNormal ) * ( texture2D( displacementMap, vDisplacementMapUv ).x * displacementScale + displacementBias );
#endif`,As=`#ifdef USE_EMISSIVEMAP
	vec4 emissiveColor = texture2D( emissiveMap, vEmissiveMapUv );
	#ifdef DECODE_VIDEO_TEXTURE_EMISSIVE
		emissiveColor = sRGBTransferEOTF( emissiveColor );
	#endif
	totalEmissiveRadiance *= emissiveColor.rgb;
#endif`,Rs=`#ifdef USE_EMISSIVEMAP
	uniform sampler2D emissiveMap;
#endif`,bs="gl_FragColor = linearToOutputTexel( gl_FragColor );",Cs=`vec4 LinearTransferOETF( in vec4 value ) {
	return value;
}
vec4 sRGBTransferEOTF( in vec4 value ) {
	return vec4( mix( pow( value.rgb * 0.9478672986 + vec3( 0.0521327014 ), vec3( 2.4 ) ), value.rgb * 0.0773993808, vec3( lessThanEqual( value.rgb, vec3( 0.04045 ) ) ) ), value.a );
}
vec4 sRGBTransferOETF( in vec4 value ) {
	return vec4( mix( pow( value.rgb, vec3( 0.41666 ) ) * 1.055 - vec3( 0.055 ), value.rgb * 12.92, vec3( lessThanEqual( value.rgb, vec3( 0.0031308 ) ) ) ), value.a );
}`,Ps=`#ifdef USE_ENVMAP
	#ifdef ENV_WORLDPOS
		vec3 cameraToFrag;
		if ( isOrthographic ) {
			cameraToFrag = normalize( vec3( - viewMatrix[ 0 ][ 2 ], - viewMatrix[ 1 ][ 2 ], - viewMatrix[ 2 ][ 2 ] ) );
		} else {
			cameraToFrag = normalize( vWorldPosition - cameraPosition );
		}
		vec3 worldNormal = inverseTransformDirection( normal, viewMatrix );
		#ifdef ENVMAP_MODE_REFLECTION
			vec3 reflectVec = reflect( cameraToFrag, worldNormal );
		#else
			vec3 reflectVec = refract( cameraToFrag, worldNormal, refractionRatio );
		#endif
	#else
		vec3 reflectVec = vReflect;
	#endif
	#ifdef ENVMAP_TYPE_CUBE
		vec4 envColor = textureCube( envMap, envMapRotation * vec3( flipEnvMap * reflectVec.x, reflectVec.yz ) );
	#else
		vec4 envColor = vec4( 0.0 );
	#endif
	#ifdef ENVMAP_BLENDING_MULTIPLY
		outgoingLight = mix( outgoingLight, outgoingLight * envColor.xyz, specularStrength * reflectivity );
	#elif defined( ENVMAP_BLENDING_MIX )
		outgoingLight = mix( outgoingLight, envColor.xyz, specularStrength * reflectivity );
	#elif defined( ENVMAP_BLENDING_ADD )
		outgoingLight += envColor.xyz * specularStrength * reflectivity;
	#endif
#endif`,ws=`#ifdef USE_ENVMAP
	uniform float envMapIntensity;
	uniform float flipEnvMap;
	uniform mat3 envMapRotation;
	#ifdef ENVMAP_TYPE_CUBE
		uniform samplerCube envMap;
	#else
		uniform sampler2D envMap;
	#endif
	
#endif`,Ds=`#ifdef USE_ENVMAP
	uniform float reflectivity;
	#if defined( USE_BUMPMAP ) || defined( USE_NORMALMAP ) || defined( PHONG ) || defined( LAMBERT )
		#define ENV_WORLDPOS
	#endif
	#ifdef ENV_WORLDPOS
		varying vec3 vWorldPosition;
		uniform float refractionRatio;
	#else
		varying vec3 vReflect;
	#endif
#endif`,Ls=`#ifdef USE_ENVMAP
	#if defined( USE_BUMPMAP ) || defined( USE_NORMALMAP ) || defined( PHONG ) || defined( LAMBERT )
		#define ENV_WORLDPOS
	#endif
	#ifdef ENV_WORLDPOS
		
		varying vec3 vWorldPosition;
	#else
		varying vec3 vReflect;
		uniform float refractionRatio;
	#endif
#endif`,Us=`#ifdef USE_ENVMAP
	#ifdef ENV_WORLDPOS
		vWorldPosition = worldPosition.xyz;
	#else
		vec3 cameraToVertex;
		if ( isOrthographic ) {
			cameraToVertex = normalize( vec3( - viewMatrix[ 0 ][ 2 ], - viewMatrix[ 1 ][ 2 ], - viewMatrix[ 2 ][ 2 ] ) );
		} else {
			cameraToVertex = normalize( worldPosition.xyz - cameraPosition );
		}
		vec3 worldNormal = inverseTransformDirection( transformedNormal, viewMatrix );
		#ifdef ENVMAP_MODE_REFLECTION
			vReflect = reflect( cameraToVertex, worldNormal );
		#else
			vReflect = refract( cameraToVertex, worldNormal, refractionRatio );
		#endif
	#endif
#endif`,ys=`#ifdef USE_FOG
	vFogDepth = - mvPosition.z;
#endif`,Is=`#ifdef USE_FOG
	varying float vFogDepth;
#endif`,Ns=`#ifdef USE_FOG
	#ifdef FOG_EXP2
		float fogFactor = 1.0 - exp( - fogDensity * fogDensity * vFogDepth * vFogDepth );
	#else
		float fogFactor = smoothstep( fogNear, fogFar, vFogDepth );
	#endif
	gl_FragColor.rgb = mix( gl_FragColor.rgb, fogColor, fogFactor );
#endif`,Os=`#ifdef USE_FOG
	uniform vec3 fogColor;
	varying float vFogDepth;
	#ifdef FOG_EXP2
		uniform float fogDensity;
	#else
		uniform float fogNear;
		uniform float fogFar;
	#endif
#endif`,Fs=`#ifdef USE_GRADIENTMAP
	uniform sampler2D gradientMap;
#endif
vec3 getGradientIrradiance( vec3 normal, vec3 lightDirection ) {
	float dotNL = dot( normal, lightDirection );
	vec2 coord = vec2( dotNL * 0.5 + 0.5, 0.0 );
	#ifdef USE_GRADIENTMAP
		return vec3( texture2D( gradientMap, coord ).r );
	#else
		vec2 fw = fwidth( coord ) * 0.5;
		return mix( vec3( 0.7 ), vec3( 1.0 ), smoothstep( 0.7 - fw.x, 0.7 + fw.x, coord.x ) );
	#endif
}`,Bs=`#ifdef USE_LIGHTMAP
	uniform sampler2D lightMap;
	uniform float lightMapIntensity;
#endif`,Hs=`LambertMaterial material;
material.diffuseColor = diffuseColor.rgb;
material.specularStrength = specularStrength;`,Gs=`varying vec3 vViewPosition;
struct LambertMaterial {
	vec3 diffuseColor;
	float specularStrength;
};
void RE_Direct_Lambert( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in LambertMaterial material, inout ReflectedLight reflectedLight ) {
	float dotNL = saturate( dot( geometryNormal, directLight.direction ) );
	vec3 irradiance = dotNL * directLight.color;
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
void RE_IndirectDiffuse_Lambert( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in LambertMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#define RE_Direct				RE_Direct_Lambert
#define RE_IndirectDiffuse		RE_IndirectDiffuse_Lambert`,Vs=`uniform bool receiveShadow;
uniform vec3 ambientLightColor;
#if defined( USE_LIGHT_PROBES )
	uniform vec3 lightProbe[ 9 ];
#endif
vec3 shGetIrradianceAt( in vec3 normal, in vec3 shCoefficients[ 9 ] ) {
	float x = normal.x, y = normal.y, z = normal.z;
	vec3 result = shCoefficients[ 0 ] * 0.886227;
	result += shCoefficients[ 1 ] * 2.0 * 0.511664 * y;
	result += shCoefficients[ 2 ] * 2.0 * 0.511664 * z;
	result += shCoefficients[ 3 ] * 2.0 * 0.511664 * x;
	result += shCoefficients[ 4 ] * 2.0 * 0.429043 * x * y;
	result += shCoefficients[ 5 ] * 2.0 * 0.429043 * y * z;
	result += shCoefficients[ 6 ] * ( 0.743125 * z * z - 0.247708 );
	result += shCoefficients[ 7 ] * 2.0 * 0.429043 * x * z;
	result += shCoefficients[ 8 ] * 0.429043 * ( x * x - y * y );
	return result;
}
vec3 getLightProbeIrradiance( const in vec3 lightProbe[ 9 ], const in vec3 normal ) {
	vec3 worldNormal = inverseTransformDirection( normal, viewMatrix );
	vec3 irradiance = shGetIrradianceAt( worldNormal, lightProbe );
	return irradiance;
}
vec3 getAmbientLightIrradiance( const in vec3 ambientLightColor ) {
	vec3 irradiance = ambientLightColor;
	return irradiance;
}
float getDistanceAttenuation( const in float lightDistance, const in float cutoffDistance, const in float decayExponent ) {
	float distanceFalloff = 1.0 / max( pow( lightDistance, decayExponent ), 0.01 );
	if ( cutoffDistance > 0.0 ) {
		distanceFalloff *= pow2( saturate( 1.0 - pow4( lightDistance / cutoffDistance ) ) );
	}
	return distanceFalloff;
}
float getSpotAttenuation( const in float coneCosine, const in float penumbraCosine, const in float angleCosine ) {
	return smoothstep( coneCosine, penumbraCosine, angleCosine );
}
#if NUM_DIR_LIGHTS > 0
	struct DirectionalLight {
		vec3 direction;
		vec3 color;
	};
	uniform DirectionalLight directionalLights[ NUM_DIR_LIGHTS ];
	void getDirectionalLightInfo( const in DirectionalLight directionalLight, out IncidentLight light ) {
		light.color = directionalLight.color;
		light.direction = directionalLight.direction;
		light.visible = true;
	}
#endif
#if NUM_POINT_LIGHTS > 0
	struct PointLight {
		vec3 position;
		vec3 color;
		float distance;
		float decay;
	};
	uniform PointLight pointLights[ NUM_POINT_LIGHTS ];
	void getPointLightInfo( const in PointLight pointLight, const in vec3 geometryPosition, out IncidentLight light ) {
		vec3 lVector = pointLight.position - geometryPosition;
		light.direction = normalize( lVector );
		float lightDistance = length( lVector );
		light.color = pointLight.color;
		light.color *= getDistanceAttenuation( lightDistance, pointLight.distance, pointLight.decay );
		light.visible = ( light.color != vec3( 0.0 ) );
	}
#endif
#if NUM_SPOT_LIGHTS > 0
	struct SpotLight {
		vec3 position;
		vec3 direction;
		vec3 color;
		float distance;
		float decay;
		float coneCos;
		float penumbraCos;
	};
	uniform SpotLight spotLights[ NUM_SPOT_LIGHTS ];
	void getSpotLightInfo( const in SpotLight spotLight, const in vec3 geometryPosition, out IncidentLight light ) {
		vec3 lVector = spotLight.position - geometryPosition;
		light.direction = normalize( lVector );
		float angleCos = dot( light.direction, spotLight.direction );
		float spotAttenuation = getSpotAttenuation( spotLight.coneCos, spotLight.penumbraCos, angleCos );
		if ( spotAttenuation > 0.0 ) {
			float lightDistance = length( lVector );
			light.color = spotLight.color * spotAttenuation;
			light.color *= getDistanceAttenuation( lightDistance, spotLight.distance, spotLight.decay );
			light.visible = ( light.color != vec3( 0.0 ) );
		} else {
			light.color = vec3( 0.0 );
			light.visible = false;
		}
	}
#endif
#if NUM_RECT_AREA_LIGHTS > 0
	struct RectAreaLight {
		vec3 color;
		vec3 position;
		vec3 halfWidth;
		vec3 halfHeight;
	};
	uniform sampler2D ltc_1;	uniform sampler2D ltc_2;
	uniform RectAreaLight rectAreaLights[ NUM_RECT_AREA_LIGHTS ];
#endif
#if NUM_HEMI_LIGHTS > 0
	struct HemisphereLight {
		vec3 direction;
		vec3 skyColor;
		vec3 groundColor;
	};
	uniform HemisphereLight hemisphereLights[ NUM_HEMI_LIGHTS ];
	vec3 getHemisphereLightIrradiance( const in HemisphereLight hemiLight, const in vec3 normal ) {
		float dotNL = dot( normal, hemiLight.direction );
		float hemiDiffuseWeight = 0.5 * dotNL + 0.5;
		vec3 irradiance = mix( hemiLight.groundColor, hemiLight.skyColor, hemiDiffuseWeight );
		return irradiance;
	}
#endif`,zs=`#ifdef USE_ENVMAP
	vec3 getIBLIrradiance( const in vec3 normal ) {
		#ifdef ENVMAP_TYPE_CUBE_UV
			vec3 worldNormal = inverseTransformDirection( normal, viewMatrix );
			vec4 envMapColor = textureCubeUV( envMap, envMapRotation * worldNormal, 1.0 );
			return PI * envMapColor.rgb * envMapIntensity;
		#else
			return vec3( 0.0 );
		#endif
	}
	vec3 getIBLRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness ) {
		#ifdef ENVMAP_TYPE_CUBE_UV
			vec3 reflectVec = reflect( - viewDir, normal );
			reflectVec = normalize( mix( reflectVec, normal, roughness * roughness) );
			reflectVec = inverseTransformDirection( reflectVec, viewMatrix );
			vec4 envMapColor = textureCubeUV( envMap, envMapRotation * reflectVec, roughness );
			return envMapColor.rgb * envMapIntensity;
		#else
			return vec3( 0.0 );
		#endif
	}
	#ifdef USE_ANISOTROPY
		vec3 getIBLAnisotropyRadiance( const in vec3 viewDir, const in vec3 normal, const in float roughness, const in vec3 bitangent, const in float anisotropy ) {
			#ifdef ENVMAP_TYPE_CUBE_UV
				vec3 bentNormal = cross( bitangent, viewDir );
				bentNormal = normalize( cross( bentNormal, bitangent ) );
				bentNormal = normalize( mix( bentNormal, normal, pow2( pow2( 1.0 - anisotropy * ( 1.0 - roughness ) ) ) ) );
				return getIBLRadiance( viewDir, bentNormal, roughness );
			#else
				return vec3( 0.0 );
			#endif
		}
	#endif
#endif`,ks=`ToonMaterial material;
material.diffuseColor = diffuseColor.rgb;`,Ws=`varying vec3 vViewPosition;
struct ToonMaterial {
	vec3 diffuseColor;
};
void RE_Direct_Toon( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in ToonMaterial material, inout ReflectedLight reflectedLight ) {
	vec3 irradiance = getGradientIrradiance( geometryNormal, directLight.direction ) * directLight.color;
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
void RE_IndirectDiffuse_Toon( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in ToonMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#define RE_Direct				RE_Direct_Toon
#define RE_IndirectDiffuse		RE_IndirectDiffuse_Toon`,Xs=`BlinnPhongMaterial material;
material.diffuseColor = diffuseColor.rgb;
material.specularColor = specular;
material.specularShininess = shininess;
material.specularStrength = specularStrength;`,Ys=`varying vec3 vViewPosition;
struct BlinnPhongMaterial {
	vec3 diffuseColor;
	vec3 specularColor;
	float specularShininess;
	float specularStrength;
};
void RE_Direct_BlinnPhong( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in BlinnPhongMaterial material, inout ReflectedLight reflectedLight ) {
	float dotNL = saturate( dot( geometryNormal, directLight.direction ) );
	vec3 irradiance = dotNL * directLight.color;
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
	reflectedLight.directSpecular += irradiance * BRDF_BlinnPhong( directLight.direction, geometryViewDir, geometryNormal, material.specularColor, material.specularShininess ) * material.specularStrength;
}
void RE_IndirectDiffuse_BlinnPhong( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in BlinnPhongMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
#define RE_Direct				RE_Direct_BlinnPhong
#define RE_IndirectDiffuse		RE_IndirectDiffuse_BlinnPhong`,Ks=`PhysicalMaterial material;
material.diffuseColor = diffuseColor.rgb * ( 1.0 - metalnessFactor );
vec3 dxy = max( abs( dFdx( nonPerturbedNormal ) ), abs( dFdy( nonPerturbedNormal ) ) );
float geometryRoughness = max( max( dxy.x, dxy.y ), dxy.z );
material.roughness = max( roughnessFactor, 0.0525 );material.roughness += geometryRoughness;
material.roughness = min( material.roughness, 1.0 );
#ifdef IOR
	material.ior = ior;
	#ifdef USE_SPECULAR
		float specularIntensityFactor = specularIntensity;
		vec3 specularColorFactor = specularColor;
		#ifdef USE_SPECULAR_COLORMAP
			specularColorFactor *= texture2D( specularColorMap, vSpecularColorMapUv ).rgb;
		#endif
		#ifdef USE_SPECULAR_INTENSITYMAP
			specularIntensityFactor *= texture2D( specularIntensityMap, vSpecularIntensityMapUv ).a;
		#endif
		material.specularF90 = mix( specularIntensityFactor, 1.0, metalnessFactor );
	#else
		float specularIntensityFactor = 1.0;
		vec3 specularColorFactor = vec3( 1.0 );
		material.specularF90 = 1.0;
	#endif
	material.specularColor = mix( min( pow2( ( material.ior - 1.0 ) / ( material.ior + 1.0 ) ) * specularColorFactor, vec3( 1.0 ) ) * specularIntensityFactor, diffuseColor.rgb, metalnessFactor );
#else
	material.specularColor = mix( vec3( 0.04 ), diffuseColor.rgb, metalnessFactor );
	material.specularF90 = 1.0;
#endif
#ifdef USE_CLEARCOAT
	material.clearcoat = clearcoat;
	material.clearcoatRoughness = clearcoatRoughness;
	material.clearcoatF0 = vec3( 0.04 );
	material.clearcoatF90 = 1.0;
	#ifdef USE_CLEARCOATMAP
		material.clearcoat *= texture2D( clearcoatMap, vClearcoatMapUv ).x;
	#endif
	#ifdef USE_CLEARCOAT_ROUGHNESSMAP
		material.clearcoatRoughness *= texture2D( clearcoatRoughnessMap, vClearcoatRoughnessMapUv ).y;
	#endif
	material.clearcoat = saturate( material.clearcoat );	material.clearcoatRoughness = max( material.clearcoatRoughness, 0.0525 );
	material.clearcoatRoughness += geometryRoughness;
	material.clearcoatRoughness = min( material.clearcoatRoughness, 1.0 );
#endif
#ifdef USE_DISPERSION
	material.dispersion = dispersion;
#endif
#ifdef USE_IRIDESCENCE
	material.iridescence = iridescence;
	material.iridescenceIOR = iridescenceIOR;
	#ifdef USE_IRIDESCENCEMAP
		material.iridescence *= texture2D( iridescenceMap, vIridescenceMapUv ).r;
	#endif
	#ifdef USE_IRIDESCENCE_THICKNESSMAP
		material.iridescenceThickness = (iridescenceThicknessMaximum - iridescenceThicknessMinimum) * texture2D( iridescenceThicknessMap, vIridescenceThicknessMapUv ).g + iridescenceThicknessMinimum;
	#else
		material.iridescenceThickness = iridescenceThicknessMaximum;
	#endif
#endif
#ifdef USE_SHEEN
	material.sheenColor = sheenColor;
	#ifdef USE_SHEEN_COLORMAP
		material.sheenColor *= texture2D( sheenColorMap, vSheenColorMapUv ).rgb;
	#endif
	material.sheenRoughness = clamp( sheenRoughness, 0.07, 1.0 );
	#ifdef USE_SHEEN_ROUGHNESSMAP
		material.sheenRoughness *= texture2D( sheenRoughnessMap, vSheenRoughnessMapUv ).a;
	#endif
#endif
#ifdef USE_ANISOTROPY
	#ifdef USE_ANISOTROPYMAP
		mat2 anisotropyMat = mat2( anisotropyVector.x, anisotropyVector.y, - anisotropyVector.y, anisotropyVector.x );
		vec3 anisotropyPolar = texture2D( anisotropyMap, vAnisotropyMapUv ).rgb;
		vec2 anisotropyV = anisotropyMat * normalize( 2.0 * anisotropyPolar.rg - vec2( 1.0 ) ) * anisotropyPolar.b;
	#else
		vec2 anisotropyV = anisotropyVector;
	#endif
	material.anisotropy = length( anisotropyV );
	if( material.anisotropy == 0.0 ) {
		anisotropyV = vec2( 1.0, 0.0 );
	} else {
		anisotropyV /= material.anisotropy;
		material.anisotropy = saturate( material.anisotropy );
	}
	material.alphaT = mix( pow2( material.roughness ), 1.0, pow2( material.anisotropy ) );
	material.anisotropyT = tbn[ 0 ] * anisotropyV.x + tbn[ 1 ] * anisotropyV.y;
	material.anisotropyB = tbn[ 1 ] * anisotropyV.x - tbn[ 0 ] * anisotropyV.y;
#endif`,qs=`struct PhysicalMaterial {
	vec3 diffuseColor;
	float roughness;
	vec3 specularColor;
	float specularF90;
	float dispersion;
	#ifdef USE_CLEARCOAT
		float clearcoat;
		float clearcoatRoughness;
		vec3 clearcoatF0;
		float clearcoatF90;
	#endif
	#ifdef USE_IRIDESCENCE
		float iridescence;
		float iridescenceIOR;
		float iridescenceThickness;
		vec3 iridescenceFresnel;
		vec3 iridescenceF0;
	#endif
	#ifdef USE_SHEEN
		vec3 sheenColor;
		float sheenRoughness;
	#endif
	#ifdef IOR
		float ior;
	#endif
	#ifdef USE_TRANSMISSION
		float transmission;
		float transmissionAlpha;
		float thickness;
		float attenuationDistance;
		vec3 attenuationColor;
	#endif
	#ifdef USE_ANISOTROPY
		float anisotropy;
		float alphaT;
		vec3 anisotropyT;
		vec3 anisotropyB;
	#endif
};
vec3 clearcoatSpecularDirect = vec3( 0.0 );
vec3 clearcoatSpecularIndirect = vec3( 0.0 );
vec3 sheenSpecularDirect = vec3( 0.0 );
vec3 sheenSpecularIndirect = vec3(0.0 );
vec3 Schlick_to_F0( const in vec3 f, const in float f90, const in float dotVH ) {
    float x = clamp( 1.0 - dotVH, 0.0, 1.0 );
    float x2 = x * x;
    float x5 = clamp( x * x2 * x2, 0.0, 0.9999 );
    return ( f - vec3( f90 ) * x5 ) / ( 1.0 - x5 );
}
float V_GGX_SmithCorrelated( const in float alpha, const in float dotNL, const in float dotNV ) {
	float a2 = pow2( alpha );
	float gv = dotNL * sqrt( a2 + ( 1.0 - a2 ) * pow2( dotNV ) );
	float gl = dotNV * sqrt( a2 + ( 1.0 - a2 ) * pow2( dotNL ) );
	return 0.5 / max( gv + gl, EPSILON );
}
float D_GGX( const in float alpha, const in float dotNH ) {
	float a2 = pow2( alpha );
	float denom = pow2( dotNH ) * ( a2 - 1.0 ) + 1.0;
	return RECIPROCAL_PI * a2 / pow2( denom );
}
#ifdef USE_ANISOTROPY
	float V_GGX_SmithCorrelated_Anisotropic( const in float alphaT, const in float alphaB, const in float dotTV, const in float dotBV, const in float dotTL, const in float dotBL, const in float dotNV, const in float dotNL ) {
		float gv = dotNL * length( vec3( alphaT * dotTV, alphaB * dotBV, dotNV ) );
		float gl = dotNV * length( vec3( alphaT * dotTL, alphaB * dotBL, dotNL ) );
		float v = 0.5 / ( gv + gl );
		return saturate(v);
	}
	float D_GGX_Anisotropic( const in float alphaT, const in float alphaB, const in float dotNH, const in float dotTH, const in float dotBH ) {
		float a2 = alphaT * alphaB;
		highp vec3 v = vec3( alphaB * dotTH, alphaT * dotBH, a2 * dotNH );
		highp float v2 = dot( v, v );
		float w2 = a2 / v2;
		return RECIPROCAL_PI * a2 * pow2 ( w2 );
	}
#endif
#ifdef USE_CLEARCOAT
	vec3 BRDF_GGX_Clearcoat( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in PhysicalMaterial material) {
		vec3 f0 = material.clearcoatF0;
		float f90 = material.clearcoatF90;
		float roughness = material.clearcoatRoughness;
		float alpha = pow2( roughness );
		vec3 halfDir = normalize( lightDir + viewDir );
		float dotNL = saturate( dot( normal, lightDir ) );
		float dotNV = saturate( dot( normal, viewDir ) );
		float dotNH = saturate( dot( normal, halfDir ) );
		float dotVH = saturate( dot( viewDir, halfDir ) );
		vec3 F = F_Schlick( f0, f90, dotVH );
		float V = V_GGX_SmithCorrelated( alpha, dotNL, dotNV );
		float D = D_GGX( alpha, dotNH );
		return F * ( V * D );
	}
#endif
vec3 BRDF_GGX( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, const in PhysicalMaterial material ) {
	vec3 f0 = material.specularColor;
	float f90 = material.specularF90;
	float roughness = material.roughness;
	float alpha = pow2( roughness );
	vec3 halfDir = normalize( lightDir + viewDir );
	float dotNL = saturate( dot( normal, lightDir ) );
	float dotNV = saturate( dot( normal, viewDir ) );
	float dotNH = saturate( dot( normal, halfDir ) );
	float dotVH = saturate( dot( viewDir, halfDir ) );
	vec3 F = F_Schlick( f0, f90, dotVH );
	#ifdef USE_IRIDESCENCE
		F = mix( F, material.iridescenceFresnel, material.iridescence );
	#endif
	#ifdef USE_ANISOTROPY
		float dotTL = dot( material.anisotropyT, lightDir );
		float dotTV = dot( material.anisotropyT, viewDir );
		float dotTH = dot( material.anisotropyT, halfDir );
		float dotBL = dot( material.anisotropyB, lightDir );
		float dotBV = dot( material.anisotropyB, viewDir );
		float dotBH = dot( material.anisotropyB, halfDir );
		float V = V_GGX_SmithCorrelated_Anisotropic( material.alphaT, alpha, dotTV, dotBV, dotTL, dotBL, dotNV, dotNL );
		float D = D_GGX_Anisotropic( material.alphaT, alpha, dotNH, dotTH, dotBH );
	#else
		float V = V_GGX_SmithCorrelated( alpha, dotNL, dotNV );
		float D = D_GGX( alpha, dotNH );
	#endif
	return F * ( V * D );
}
vec2 LTC_Uv( const in vec3 N, const in vec3 V, const in float roughness ) {
	const float LUT_SIZE = 64.0;
	const float LUT_SCALE = ( LUT_SIZE - 1.0 ) / LUT_SIZE;
	const float LUT_BIAS = 0.5 / LUT_SIZE;
	float dotNV = saturate( dot( N, V ) );
	vec2 uv = vec2( roughness, sqrt( 1.0 - dotNV ) );
	uv = uv * LUT_SCALE + LUT_BIAS;
	return uv;
}
float LTC_ClippedSphereFormFactor( const in vec3 f ) {
	float l = length( f );
	return max( ( l * l + f.z ) / ( l + 1.0 ), 0.0 );
}
vec3 LTC_EdgeVectorFormFactor( const in vec3 v1, const in vec3 v2 ) {
	float x = dot( v1, v2 );
	float y = abs( x );
	float a = 0.8543985 + ( 0.4965155 + 0.0145206 * y ) * y;
	float b = 3.4175940 + ( 4.1616724 + y ) * y;
	float v = a / b;
	float theta_sintheta = ( x > 0.0 ) ? v : 0.5 * inversesqrt( max( 1.0 - x * x, 1e-7 ) ) - v;
	return cross( v1, v2 ) * theta_sintheta;
}
vec3 LTC_Evaluate( const in vec3 N, const in vec3 V, const in vec3 P, const in mat3 mInv, const in vec3 rectCoords[ 4 ] ) {
	vec3 v1 = rectCoords[ 1 ] - rectCoords[ 0 ];
	vec3 v2 = rectCoords[ 3 ] - rectCoords[ 0 ];
	vec3 lightNormal = cross( v1, v2 );
	if( dot( lightNormal, P - rectCoords[ 0 ] ) < 0.0 ) return vec3( 0.0 );
	vec3 T1, T2;
	T1 = normalize( V - N * dot( V, N ) );
	T2 = - cross( N, T1 );
	mat3 mat = mInv * transposeMat3( mat3( T1, T2, N ) );
	vec3 coords[ 4 ];
	coords[ 0 ] = mat * ( rectCoords[ 0 ] - P );
	coords[ 1 ] = mat * ( rectCoords[ 1 ] - P );
	coords[ 2 ] = mat * ( rectCoords[ 2 ] - P );
	coords[ 3 ] = mat * ( rectCoords[ 3 ] - P );
	coords[ 0 ] = normalize( coords[ 0 ] );
	coords[ 1 ] = normalize( coords[ 1 ] );
	coords[ 2 ] = normalize( coords[ 2 ] );
	coords[ 3 ] = normalize( coords[ 3 ] );
	vec3 vectorFormFactor = vec3( 0.0 );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 0 ], coords[ 1 ] );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 1 ], coords[ 2 ] );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 2 ], coords[ 3 ] );
	vectorFormFactor += LTC_EdgeVectorFormFactor( coords[ 3 ], coords[ 0 ] );
	float result = LTC_ClippedSphereFormFactor( vectorFormFactor );
	return vec3( result );
}
#if defined( USE_SHEEN )
float D_Charlie( float roughness, float dotNH ) {
	float alpha = pow2( roughness );
	float invAlpha = 1.0 / alpha;
	float cos2h = dotNH * dotNH;
	float sin2h = max( 1.0 - cos2h, 0.0078125 );
	return ( 2.0 + invAlpha ) * pow( sin2h, invAlpha * 0.5 ) / ( 2.0 * PI );
}
float V_Neubelt( float dotNV, float dotNL ) {
	return saturate( 1.0 / ( 4.0 * ( dotNL + dotNV - dotNL * dotNV ) ) );
}
vec3 BRDF_Sheen( const in vec3 lightDir, const in vec3 viewDir, const in vec3 normal, vec3 sheenColor, const in float sheenRoughness ) {
	vec3 halfDir = normalize( lightDir + viewDir );
	float dotNL = saturate( dot( normal, lightDir ) );
	float dotNV = saturate( dot( normal, viewDir ) );
	float dotNH = saturate( dot( normal, halfDir ) );
	float D = D_Charlie( sheenRoughness, dotNH );
	float V = V_Neubelt( dotNV, dotNL );
	return sheenColor * ( D * V );
}
#endif
float IBLSheenBRDF( const in vec3 normal, const in vec3 viewDir, const in float roughness ) {
	float dotNV = saturate( dot( normal, viewDir ) );
	float r2 = roughness * roughness;
	float a = roughness < 0.25 ? -339.2 * r2 + 161.4 * roughness - 25.9 : -8.48 * r2 + 14.3 * roughness - 9.95;
	float b = roughness < 0.25 ? 44.0 * r2 - 23.7 * roughness + 3.26 : 1.97 * r2 - 3.27 * roughness + 0.72;
	float DG = exp( a * dotNV + b ) + ( roughness < 0.25 ? 0.0 : 0.1 * ( roughness - 0.25 ) );
	return saturate( DG * RECIPROCAL_PI );
}
vec2 DFGApprox( const in vec3 normal, const in vec3 viewDir, const in float roughness ) {
	float dotNV = saturate( dot( normal, viewDir ) );
	const vec4 c0 = vec4( - 1, - 0.0275, - 0.572, 0.022 );
	const vec4 c1 = vec4( 1, 0.0425, 1.04, - 0.04 );
	vec4 r = roughness * c0 + c1;
	float a004 = min( r.x * r.x, exp2( - 9.28 * dotNV ) ) * r.x + r.y;
	vec2 fab = vec2( - 1.04, 1.04 ) * a004 + r.zw;
	return fab;
}
vec3 EnvironmentBRDF( const in vec3 normal, const in vec3 viewDir, const in vec3 specularColor, const in float specularF90, const in float roughness ) {
	vec2 fab = DFGApprox( normal, viewDir, roughness );
	return specularColor * fab.x + specularF90 * fab.y;
}
#ifdef USE_IRIDESCENCE
void computeMultiscatteringIridescence( const in vec3 normal, const in vec3 viewDir, const in vec3 specularColor, const in float specularF90, const in float iridescence, const in vec3 iridescenceF0, const in float roughness, inout vec3 singleScatter, inout vec3 multiScatter ) {
#else
void computeMultiscattering( const in vec3 normal, const in vec3 viewDir, const in vec3 specularColor, const in float specularF90, const in float roughness, inout vec3 singleScatter, inout vec3 multiScatter ) {
#endif
	vec2 fab = DFGApprox( normal, viewDir, roughness );
	#ifdef USE_IRIDESCENCE
		vec3 Fr = mix( specularColor, iridescenceF0, iridescence );
	#else
		vec3 Fr = specularColor;
	#endif
	vec3 FssEss = Fr * fab.x + specularF90 * fab.y;
	float Ess = fab.x + fab.y;
	float Ems = 1.0 - Ess;
	vec3 Favg = Fr + ( 1.0 - Fr ) * 0.047619;	vec3 Fms = FssEss * Favg / ( 1.0 - Ems * Favg );
	singleScatter += FssEss;
	multiScatter += Fms * Ems;
}
#if NUM_RECT_AREA_LIGHTS > 0
	void RE_Direct_RectArea_Physical( const in RectAreaLight rectAreaLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
		vec3 normal = geometryNormal;
		vec3 viewDir = geometryViewDir;
		vec3 position = geometryPosition;
		vec3 lightPos = rectAreaLight.position;
		vec3 halfWidth = rectAreaLight.halfWidth;
		vec3 halfHeight = rectAreaLight.halfHeight;
		vec3 lightColor = rectAreaLight.color;
		float roughness = material.roughness;
		vec3 rectCoords[ 4 ];
		rectCoords[ 0 ] = lightPos + halfWidth - halfHeight;		rectCoords[ 1 ] = lightPos - halfWidth - halfHeight;
		rectCoords[ 2 ] = lightPos - halfWidth + halfHeight;
		rectCoords[ 3 ] = lightPos + halfWidth + halfHeight;
		vec2 uv = LTC_Uv( normal, viewDir, roughness );
		vec4 t1 = texture2D( ltc_1, uv );
		vec4 t2 = texture2D( ltc_2, uv );
		mat3 mInv = mat3(
			vec3( t1.x, 0, t1.y ),
			vec3(    0, 1,    0 ),
			vec3( t1.z, 0, t1.w )
		);
		vec3 fresnel = ( material.specularColor * t2.x + ( vec3( 1.0 ) - material.specularColor ) * t2.y );
		reflectedLight.directSpecular += lightColor * fresnel * LTC_Evaluate( normal, viewDir, position, mInv, rectCoords );
		reflectedLight.directDiffuse += lightColor * material.diffuseColor * LTC_Evaluate( normal, viewDir, position, mat3( 1.0 ), rectCoords );
	}
#endif
void RE_Direct_Physical( const in IncidentLight directLight, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
	float dotNL = saturate( dot( geometryNormal, directLight.direction ) );
	vec3 irradiance = dotNL * directLight.color;
	#ifdef USE_CLEARCOAT
		float dotNLcc = saturate( dot( geometryClearcoatNormal, directLight.direction ) );
		vec3 ccIrradiance = dotNLcc * directLight.color;
		clearcoatSpecularDirect += ccIrradiance * BRDF_GGX_Clearcoat( directLight.direction, geometryViewDir, geometryClearcoatNormal, material );
	#endif
	#ifdef USE_SHEEN
		sheenSpecularDirect += irradiance * BRDF_Sheen( directLight.direction, geometryViewDir, geometryNormal, material.sheenColor, material.sheenRoughness );
	#endif
	reflectedLight.directSpecular += irradiance * BRDF_GGX( directLight.direction, geometryViewDir, geometryNormal, material );
	reflectedLight.directDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
void RE_IndirectDiffuse_Physical( const in vec3 irradiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight ) {
	reflectedLight.indirectDiffuse += irradiance * BRDF_Lambert( material.diffuseColor );
}
void RE_IndirectSpecular_Physical( const in vec3 radiance, const in vec3 irradiance, const in vec3 clearcoatRadiance, const in vec3 geometryPosition, const in vec3 geometryNormal, const in vec3 geometryViewDir, const in vec3 geometryClearcoatNormal, const in PhysicalMaterial material, inout ReflectedLight reflectedLight) {
	#ifdef USE_CLEARCOAT
		clearcoatSpecularIndirect += clearcoatRadiance * EnvironmentBRDF( geometryClearcoatNormal, geometryViewDir, material.clearcoatF0, material.clearcoatF90, material.clearcoatRoughness );
	#endif
	#ifdef USE_SHEEN
		sheenSpecularIndirect += irradiance * material.sheenColor * IBLSheenBRDF( geometryNormal, geometryViewDir, material.sheenRoughness );
	#endif
	vec3 singleScattering = vec3( 0.0 );
	vec3 multiScattering = vec3( 0.0 );
	vec3 cosineWeightedIrradiance = irradiance * RECIPROCAL_PI;
	#ifdef USE_IRIDESCENCE
		computeMultiscatteringIridescence( geometryNormal, geometryViewDir, material.specularColor, material.specularF90, material.iridescence, material.iridescenceFresnel, material.roughness, singleScattering, multiScattering );
	#else
		computeMultiscattering( geometryNormal, geometryViewDir, material.specularColor, material.specularF90, material.roughness, singleScattering, multiScattering );
	#endif
	vec3 totalScattering = singleScattering + multiScattering;
	vec3 diffuse = material.diffuseColor * ( 1.0 - max( max( totalScattering.r, totalScattering.g ), totalScattering.b ) );
	reflectedLight.indirectSpecular += radiance * singleScattering;
	reflectedLight.indirectSpecular += multiScattering * cosineWeightedIrradiance;
	reflectedLight.indirectDiffuse += diffuse * cosineWeightedIrradiance;
}
#define RE_Direct				RE_Direct_Physical
#define RE_Direct_RectArea		RE_Direct_RectArea_Physical
#define RE_IndirectDiffuse		RE_IndirectDiffuse_Physical
#define RE_IndirectSpecular		RE_IndirectSpecular_Physical
float computeSpecularOcclusion( const in float dotNV, const in float ambientOcclusion, const in float roughness ) {
	return saturate( pow( dotNV + ambientOcclusion, exp2( - 16.0 * roughness - 1.0 ) ) - 1.0 + ambientOcclusion );
}`,Zs=`
vec3 geometryPosition = - vViewPosition;
vec3 geometryNormal = normal;
vec3 geometryViewDir = ( isOrthographic ) ? vec3( 0, 0, 1 ) : normalize( vViewPosition );
vec3 geometryClearcoatNormal = vec3( 0.0 );
#ifdef USE_CLEARCOAT
	geometryClearcoatNormal = clearcoatNormal;
#endif
#ifdef USE_IRIDESCENCE
	float dotNVi = saturate( dot( normal, geometryViewDir ) );
	if ( material.iridescenceThickness == 0.0 ) {
		material.iridescence = 0.0;
	} else {
		material.iridescence = saturate( material.iridescence );
	}
	if ( material.iridescence > 0.0 ) {
		material.iridescenceFresnel = evalIridescence( 1.0, material.iridescenceIOR, dotNVi, material.iridescenceThickness, material.specularColor );
		material.iridescenceF0 = Schlick_to_F0( material.iridescenceFresnel, 1.0, dotNVi );
	}
#endif
IncidentLight directLight;
#if ( NUM_POINT_LIGHTS > 0 ) && defined( RE_Direct )
	PointLight pointLight;
	#if defined( USE_SHADOWMAP ) && NUM_POINT_LIGHT_SHADOWS > 0
	PointLightShadow pointLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_POINT_LIGHTS; i ++ ) {
		pointLight = pointLights[ i ];
		getPointLightInfo( pointLight, geometryPosition, directLight );
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_POINT_LIGHT_SHADOWS )
		pointLightShadow = pointLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getPointShadow( pointShadowMap[ i ], pointLightShadow.shadowMapSize, pointLightShadow.shadowIntensity, pointLightShadow.shadowBias, pointLightShadow.shadowRadius, vPointShadowCoord[ i ], pointLightShadow.shadowCameraNear, pointLightShadow.shadowCameraFar ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_SPOT_LIGHTS > 0 ) && defined( RE_Direct )
	SpotLight spotLight;
	vec4 spotColor;
	vec3 spotLightCoord;
	bool inSpotLightMap;
	#if defined( USE_SHADOWMAP ) && NUM_SPOT_LIGHT_SHADOWS > 0
	SpotLightShadow spotLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SPOT_LIGHTS; i ++ ) {
		spotLight = spotLights[ i ];
		getSpotLightInfo( spotLight, geometryPosition, directLight );
		#if ( UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS_WITH_MAPS )
		#define SPOT_LIGHT_MAP_INDEX UNROLLED_LOOP_INDEX
		#elif ( UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS )
		#define SPOT_LIGHT_MAP_INDEX NUM_SPOT_LIGHT_MAPS
		#else
		#define SPOT_LIGHT_MAP_INDEX ( UNROLLED_LOOP_INDEX - NUM_SPOT_LIGHT_SHADOWS + NUM_SPOT_LIGHT_SHADOWS_WITH_MAPS )
		#endif
		#if ( SPOT_LIGHT_MAP_INDEX < NUM_SPOT_LIGHT_MAPS )
			spotLightCoord = vSpotLightCoord[ i ].xyz / vSpotLightCoord[ i ].w;
			inSpotLightMap = all( lessThan( abs( spotLightCoord * 2. - 1. ), vec3( 1.0 ) ) );
			spotColor = texture2D( spotLightMap[ SPOT_LIGHT_MAP_INDEX ], spotLightCoord.xy );
			directLight.color = inSpotLightMap ? directLight.color * spotColor.rgb : directLight.color;
		#endif
		#undef SPOT_LIGHT_MAP_INDEX
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS )
		spotLightShadow = spotLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( spotShadowMap[ i ], spotLightShadow.shadowMapSize, spotLightShadow.shadowIntensity, spotLightShadow.shadowBias, spotLightShadow.shadowRadius, vSpotLightCoord[ i ] ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_DIR_LIGHTS > 0 ) && defined( RE_Direct )
	DirectionalLight directionalLight;
	#if defined( USE_SHADOWMAP ) && NUM_DIR_LIGHT_SHADOWS > 0
	DirectionalLightShadow directionalLightShadow;
	#endif
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_DIR_LIGHTS; i ++ ) {
		directionalLight = directionalLights[ i ];
		getDirectionalLightInfo( directionalLight, directLight );
		#if defined( USE_SHADOWMAP ) && ( UNROLLED_LOOP_INDEX < NUM_DIR_LIGHT_SHADOWS )
		directionalLightShadow = directionalLightShadows[ i ];
		directLight.color *= ( directLight.visible && receiveShadow ) ? getShadow( directionalShadowMap[ i ], directionalLightShadow.shadowMapSize, directionalLightShadow.shadowIntensity, directionalLightShadow.shadowBias, directionalLightShadow.shadowRadius, vDirectionalShadowCoord[ i ] ) : 1.0;
		#endif
		RE_Direct( directLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if ( NUM_RECT_AREA_LIGHTS > 0 ) && defined( RE_Direct_RectArea )
	RectAreaLight rectAreaLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_RECT_AREA_LIGHTS; i ++ ) {
		rectAreaLight = rectAreaLights[ i ];
		RE_Direct_RectArea( rectAreaLight, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
	}
	#pragma unroll_loop_end
#endif
#if defined( RE_IndirectDiffuse )
	vec3 iblIrradiance = vec3( 0.0 );
	vec3 irradiance = getAmbientLightIrradiance( ambientLightColor );
	#if defined( USE_LIGHT_PROBES )
		irradiance += getLightProbeIrradiance( lightProbe, geometryNormal );
	#endif
	#if ( NUM_HEMI_LIGHTS > 0 )
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_HEMI_LIGHTS; i ++ ) {
			irradiance += getHemisphereLightIrradiance( hemisphereLights[ i ], geometryNormal );
		}
		#pragma unroll_loop_end
	#endif
#endif
#if defined( RE_IndirectSpecular )
	vec3 radiance = vec3( 0.0 );
	vec3 clearcoatRadiance = vec3( 0.0 );
#endif`,js=`#if defined( RE_IndirectDiffuse )
	#ifdef USE_LIGHTMAP
		vec4 lightMapTexel = texture2D( lightMap, vLightMapUv );
		vec3 lightMapIrradiance = lightMapTexel.rgb * lightMapIntensity;
		irradiance += lightMapIrradiance;
	#endif
	#if defined( USE_ENVMAP ) && defined( STANDARD ) && defined( ENVMAP_TYPE_CUBE_UV )
		iblIrradiance += getIBLIrradiance( geometryNormal );
	#endif
#endif
#if defined( USE_ENVMAP ) && defined( RE_IndirectSpecular )
	#ifdef USE_ANISOTROPY
		radiance += getIBLAnisotropyRadiance( geometryViewDir, geometryNormal, material.roughness, material.anisotropyB, material.anisotropy );
	#else
		radiance += getIBLRadiance( geometryViewDir, geometryNormal, material.roughness );
	#endif
	#ifdef USE_CLEARCOAT
		clearcoatRadiance += getIBLRadiance( geometryViewDir, geometryClearcoatNormal, material.clearcoatRoughness );
	#endif
#endif`,$s=`#if defined( RE_IndirectDiffuse )
	RE_IndirectDiffuse( irradiance, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
#endif
#if defined( RE_IndirectSpecular )
	RE_IndirectSpecular( radiance, iblIrradiance, clearcoatRadiance, geometryPosition, geometryNormal, geometryViewDir, geometryClearcoatNormal, material, reflectedLight );
#endif`,Qs=`#if defined( USE_LOGARITHMIC_DEPTH_BUFFER )
	gl_FragDepth = vIsPerspective == 0.0 ? gl_FragCoord.z : log2( vFragDepth ) * logDepthBufFC * 0.5;
#endif`,Js=`#if defined( USE_LOGARITHMIC_DEPTH_BUFFER )
	uniform float logDepthBufFC;
	varying float vFragDepth;
	varying float vIsPerspective;
#endif`,el=`#ifdef USE_LOGARITHMIC_DEPTH_BUFFER
	varying float vFragDepth;
	varying float vIsPerspective;
#endif`,tl=`#ifdef USE_LOGARITHMIC_DEPTH_BUFFER
	vFragDepth = 1.0 + gl_Position.w;
	vIsPerspective = float( isPerspectiveMatrix( projectionMatrix ) );
#endif`,nl=`#ifdef USE_MAP
	vec4 sampledDiffuseColor = texture2D( map, vMapUv );
	#ifdef DECODE_VIDEO_TEXTURE
		sampledDiffuseColor = sRGBTransferEOTF( sampledDiffuseColor );
	#endif
	diffuseColor *= sampledDiffuseColor;
#endif`,il=`#ifdef USE_MAP
	uniform sampler2D map;
#endif`,rl=`#if defined( USE_MAP ) || defined( USE_ALPHAMAP )
	#if defined( USE_POINTS_UV )
		vec2 uv = vUv;
	#else
		vec2 uv = ( uvTransform * vec3( gl_PointCoord.x, 1.0 - gl_PointCoord.y, 1 ) ).xy;
	#endif
#endif
#ifdef USE_MAP
	diffuseColor *= texture2D( map, uv );
#endif
#ifdef USE_ALPHAMAP
	diffuseColor.a *= texture2D( alphaMap, uv ).g;
#endif`,al=`#if defined( USE_POINTS_UV )
	varying vec2 vUv;
#else
	#if defined( USE_MAP ) || defined( USE_ALPHAMAP )
		uniform mat3 uvTransform;
	#endif
#endif
#ifdef USE_MAP
	uniform sampler2D map;
#endif
#ifdef USE_ALPHAMAP
	uniform sampler2D alphaMap;
#endif`,ol=`float metalnessFactor = metalness;
#ifdef USE_METALNESSMAP
	vec4 texelMetalness = texture2D( metalnessMap, vMetalnessMapUv );
	metalnessFactor *= texelMetalness.b;
#endif`,sl=`#ifdef USE_METALNESSMAP
	uniform sampler2D metalnessMap;
#endif`,ll=`#ifdef USE_INSTANCING_MORPH
	float morphTargetInfluences[ MORPHTARGETS_COUNT ];
	float morphTargetBaseInfluence = texelFetch( morphTexture, ivec2( 0, gl_InstanceID ), 0 ).r;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		morphTargetInfluences[i] =  texelFetch( morphTexture, ivec2( i + 1, gl_InstanceID ), 0 ).r;
	}
#endif`,cl=`#if defined( USE_MORPHCOLORS )
	vColor *= morphTargetBaseInfluence;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		#if defined( USE_COLOR_ALPHA )
			if ( morphTargetInfluences[ i ] != 0.0 ) vColor += getMorph( gl_VertexID, i, 2 ) * morphTargetInfluences[ i ];
		#elif defined( USE_COLOR )
			if ( morphTargetInfluences[ i ] != 0.0 ) vColor += getMorph( gl_VertexID, i, 2 ).rgb * morphTargetInfluences[ i ];
		#endif
	}
#endif`,fl=`#ifdef USE_MORPHNORMALS
	objectNormal *= morphTargetBaseInfluence;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		if ( morphTargetInfluences[ i ] != 0.0 ) objectNormal += getMorph( gl_VertexID, i, 1 ).xyz * morphTargetInfluences[ i ];
	}
#endif`,dl=`#ifdef USE_MORPHTARGETS
	#ifndef USE_INSTANCING_MORPH
		uniform float morphTargetBaseInfluence;
		uniform float morphTargetInfluences[ MORPHTARGETS_COUNT ];
	#endif
	uniform sampler2DArray morphTargetsTexture;
	uniform ivec2 morphTargetsTextureSize;
	vec4 getMorph( const in int vertexIndex, const in int morphTargetIndex, const in int offset ) {
		int texelIndex = vertexIndex * MORPHTARGETS_TEXTURE_STRIDE + offset;
		int y = texelIndex / morphTargetsTextureSize.x;
		int x = texelIndex - y * morphTargetsTextureSize.x;
		ivec3 morphUV = ivec3( x, y, morphTargetIndex );
		return texelFetch( morphTargetsTexture, morphUV, 0 );
	}
#endif`,ul=`#ifdef USE_MORPHTARGETS
	transformed *= morphTargetBaseInfluence;
	for ( int i = 0; i < MORPHTARGETS_COUNT; i ++ ) {
		if ( morphTargetInfluences[ i ] != 0.0 ) transformed += getMorph( gl_VertexID, i, 0 ).xyz * morphTargetInfluences[ i ];
	}
#endif`,pl=`float faceDirection = gl_FrontFacing ? 1.0 : - 1.0;
#ifdef FLAT_SHADED
	vec3 fdx = dFdx( vViewPosition );
	vec3 fdy = dFdy( vViewPosition );
	vec3 normal = normalize( cross( fdx, fdy ) );
#else
	vec3 normal = normalize( vNormal );
	#ifdef DOUBLE_SIDED
		normal *= faceDirection;
	#endif
#endif
#if defined( USE_NORMALMAP_TANGENTSPACE ) || defined( USE_CLEARCOAT_NORMALMAP ) || defined( USE_ANISOTROPY )
	#ifdef USE_TANGENT
		mat3 tbn = mat3( normalize( vTangent ), normalize( vBitangent ), normal );
	#else
		mat3 tbn = getTangentFrame( - vViewPosition, normal,
		#if defined( USE_NORMALMAP )
			vNormalMapUv
		#elif defined( USE_CLEARCOAT_NORMALMAP )
			vClearcoatNormalMapUv
		#else
			vUv
		#endif
		);
	#endif
	#if defined( DOUBLE_SIDED ) && ! defined( FLAT_SHADED )
		tbn[0] *= faceDirection;
		tbn[1] *= faceDirection;
	#endif
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	#ifdef USE_TANGENT
		mat3 tbn2 = mat3( normalize( vTangent ), normalize( vBitangent ), normal );
	#else
		mat3 tbn2 = getTangentFrame( - vViewPosition, normal, vClearcoatNormalMapUv );
	#endif
	#if defined( DOUBLE_SIDED ) && ! defined( FLAT_SHADED )
		tbn2[0] *= faceDirection;
		tbn2[1] *= faceDirection;
	#endif
#endif
vec3 nonPerturbedNormal = normal;`,hl=`#ifdef USE_NORMALMAP_OBJECTSPACE
	normal = texture2D( normalMap, vNormalMapUv ).xyz * 2.0 - 1.0;
	#ifdef FLIP_SIDED
		normal = - normal;
	#endif
	#ifdef DOUBLE_SIDED
		normal = normal * faceDirection;
	#endif
	normal = normalize( normalMatrix * normal );
#elif defined( USE_NORMALMAP_TANGENTSPACE )
	vec3 mapN = texture2D( normalMap, vNormalMapUv ).xyz * 2.0 - 1.0;
	mapN.xy *= normalScale;
	normal = normalize( tbn * mapN );
#elif defined( USE_BUMPMAP )
	normal = perturbNormalArb( - vViewPosition, normal, dHdxy_fwd(), faceDirection );
#endif`,ml=`#ifndef FLAT_SHADED
	varying vec3 vNormal;
	#ifdef USE_TANGENT
		varying vec3 vTangent;
		varying vec3 vBitangent;
	#endif
#endif`,_l=`#ifndef FLAT_SHADED
	varying vec3 vNormal;
	#ifdef USE_TANGENT
		varying vec3 vTangent;
		varying vec3 vBitangent;
	#endif
#endif`,gl=`#ifndef FLAT_SHADED
	vNormal = normalize( transformedNormal );
	#ifdef USE_TANGENT
		vTangent = normalize( transformedTangent );
		vBitangent = normalize( cross( vNormal, vTangent ) * tangent.w );
	#endif
#endif`,vl=`#ifdef USE_NORMALMAP
	uniform sampler2D normalMap;
	uniform vec2 normalScale;
#endif
#ifdef USE_NORMALMAP_OBJECTSPACE
	uniform mat3 normalMatrix;
#endif
#if ! defined ( USE_TANGENT ) && ( defined ( USE_NORMALMAP_TANGENTSPACE ) || defined ( USE_CLEARCOAT_NORMALMAP ) || defined( USE_ANISOTROPY ) )
	mat3 getTangentFrame( vec3 eye_pos, vec3 surf_norm, vec2 uv ) {
		vec3 q0 = dFdx( eye_pos.xyz );
		vec3 q1 = dFdy( eye_pos.xyz );
		vec2 st0 = dFdx( uv.st );
		vec2 st1 = dFdy( uv.st );
		vec3 N = surf_norm;
		vec3 q1perp = cross( q1, N );
		vec3 q0perp = cross( N, q0 );
		vec3 T = q1perp * st0.x + q0perp * st1.x;
		vec3 B = q1perp * st0.y + q0perp * st1.y;
		float det = max( dot( T, T ), dot( B, B ) );
		float scale = ( det == 0.0 ) ? 0.0 : inversesqrt( det );
		return mat3( T * scale, B * scale, N );
	}
#endif`,Sl=`#ifdef USE_CLEARCOAT
	vec3 clearcoatNormal = nonPerturbedNormal;
#endif`,El=`#ifdef USE_CLEARCOAT_NORMALMAP
	vec3 clearcoatMapN = texture2D( clearcoatNormalMap, vClearcoatNormalMapUv ).xyz * 2.0 - 1.0;
	clearcoatMapN.xy *= clearcoatNormalScale;
	clearcoatNormal = normalize( tbn2 * clearcoatMapN );
#endif`,Ml=`#ifdef USE_CLEARCOATMAP
	uniform sampler2D clearcoatMap;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	uniform sampler2D clearcoatNormalMap;
	uniform vec2 clearcoatNormalScale;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	uniform sampler2D clearcoatRoughnessMap;
#endif`,Tl=`#ifdef USE_IRIDESCENCEMAP
	uniform sampler2D iridescenceMap;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	uniform sampler2D iridescenceThicknessMap;
#endif`,xl=`#ifdef OPAQUE
diffuseColor.a = 1.0;
#endif
#ifdef USE_TRANSMISSION
diffuseColor.a *= material.transmissionAlpha;
#endif
gl_FragColor = vec4( outgoingLight, diffuseColor.a );`,Al=`vec3 packNormalToRGB( const in vec3 normal ) {
	return normalize( normal ) * 0.5 + 0.5;
}
vec3 unpackRGBToNormal( const in vec3 rgb ) {
	return 2.0 * rgb.xyz - 1.0;
}
const float PackUpscale = 256. / 255.;const float UnpackDownscale = 255. / 256.;const float ShiftRight8 = 1. / 256.;
const float Inv255 = 1. / 255.;
const vec4 PackFactors = vec4( 1.0, 256.0, 256.0 * 256.0, 256.0 * 256.0 * 256.0 );
const vec2 UnpackFactors2 = vec2( UnpackDownscale, 1.0 / PackFactors.g );
const vec3 UnpackFactors3 = vec3( UnpackDownscale / PackFactors.rg, 1.0 / PackFactors.b );
const vec4 UnpackFactors4 = vec4( UnpackDownscale / PackFactors.rgb, 1.0 / PackFactors.a );
vec4 packDepthToRGBA( const in float v ) {
	if( v <= 0.0 )
		return vec4( 0., 0., 0., 0. );
	if( v >= 1.0 )
		return vec4( 1., 1., 1., 1. );
	float vuf;
	float af = modf( v * PackFactors.a, vuf );
	float bf = modf( vuf * ShiftRight8, vuf );
	float gf = modf( vuf * ShiftRight8, vuf );
	return vec4( vuf * Inv255, gf * PackUpscale, bf * PackUpscale, af );
}
vec3 packDepthToRGB( const in float v ) {
	if( v <= 0.0 )
		return vec3( 0., 0., 0. );
	if( v >= 1.0 )
		return vec3( 1., 1., 1. );
	float vuf;
	float bf = modf( v * PackFactors.b, vuf );
	float gf = modf( vuf * ShiftRight8, vuf );
	return vec3( vuf * Inv255, gf * PackUpscale, bf );
}
vec2 packDepthToRG( const in float v ) {
	if( v <= 0.0 )
		return vec2( 0., 0. );
	if( v >= 1.0 )
		return vec2( 1., 1. );
	float vuf;
	float gf = modf( v * 256., vuf );
	return vec2( vuf * Inv255, gf );
}
float unpackRGBAToDepth( const in vec4 v ) {
	return dot( v, UnpackFactors4 );
}
float unpackRGBToDepth( const in vec3 v ) {
	return dot( v, UnpackFactors3 );
}
float unpackRGToDepth( const in vec2 v ) {
	return v.r * UnpackFactors2.r + v.g * UnpackFactors2.g;
}
vec4 pack2HalfToRGBA( const in vec2 v ) {
	vec4 r = vec4( v.x, fract( v.x * 255.0 ), v.y, fract( v.y * 255.0 ) );
	return vec4( r.x - r.y / 255.0, r.y, r.z - r.w / 255.0, r.w );
}
vec2 unpackRGBATo2Half( const in vec4 v ) {
	return vec2( v.x + ( v.y / 255.0 ), v.z + ( v.w / 255.0 ) );
}
float viewZToOrthographicDepth( const in float viewZ, const in float near, const in float far ) {
	return ( viewZ + near ) / ( near - far );
}
float orthographicDepthToViewZ( const in float depth, const in float near, const in float far ) {
	return depth * ( near - far ) - near;
}
float viewZToPerspectiveDepth( const in float viewZ, const in float near, const in float far ) {
	return ( ( near + viewZ ) * far ) / ( ( far - near ) * viewZ );
}
float perspectiveDepthToViewZ( const in float depth, const in float near, const in float far ) {
	return ( near * far ) / ( ( far - near ) * depth - far );
}`,Rl=`#ifdef PREMULTIPLIED_ALPHA
	gl_FragColor.rgb *= gl_FragColor.a;
#endif`,bl=`vec4 mvPosition = vec4( transformed, 1.0 );
#ifdef USE_BATCHING
	mvPosition = batchingMatrix * mvPosition;
#endif
#ifdef USE_INSTANCING
	mvPosition = instanceMatrix * mvPosition;
#endif
mvPosition = modelViewMatrix * mvPosition;
gl_Position = projectionMatrix * mvPosition;`,Cl=`#ifdef DITHERING
	gl_FragColor.rgb = dithering( gl_FragColor.rgb );
#endif`,Pl=`#ifdef DITHERING
	vec3 dithering( vec3 color ) {
		float grid_position = rand( gl_FragCoord.xy );
		vec3 dither_shift_RGB = vec3( 0.25 / 255.0, -0.25 / 255.0, 0.25 / 255.0 );
		dither_shift_RGB = mix( 2.0 * dither_shift_RGB, -2.0 * dither_shift_RGB, grid_position );
		return color + dither_shift_RGB;
	}
#endif`,wl=`float roughnessFactor = roughness;
#ifdef USE_ROUGHNESSMAP
	vec4 texelRoughness = texture2D( roughnessMap, vRoughnessMapUv );
	roughnessFactor *= texelRoughness.g;
#endif`,Dl=`#ifdef USE_ROUGHNESSMAP
	uniform sampler2D roughnessMap;
#endif`,Ll=`#if NUM_SPOT_LIGHT_COORDS > 0
	varying vec4 vSpotLightCoord[ NUM_SPOT_LIGHT_COORDS ];
#endif
#if NUM_SPOT_LIGHT_MAPS > 0
	uniform sampler2D spotLightMap[ NUM_SPOT_LIGHT_MAPS ];
#endif
#ifdef USE_SHADOWMAP
	#if NUM_DIR_LIGHT_SHADOWS > 0
		uniform sampler2D directionalShadowMap[ NUM_DIR_LIGHT_SHADOWS ];
		varying vec4 vDirectionalShadowCoord[ NUM_DIR_LIGHT_SHADOWS ];
		struct DirectionalLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform DirectionalLightShadow directionalLightShadows[ NUM_DIR_LIGHT_SHADOWS ];
	#endif
	#if NUM_SPOT_LIGHT_SHADOWS > 0
		uniform sampler2D spotShadowMap[ NUM_SPOT_LIGHT_SHADOWS ];
		struct SpotLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform SpotLightShadow spotLightShadows[ NUM_SPOT_LIGHT_SHADOWS ];
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
		uniform sampler2D pointShadowMap[ NUM_POINT_LIGHT_SHADOWS ];
		varying vec4 vPointShadowCoord[ NUM_POINT_LIGHT_SHADOWS ];
		struct PointLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
			float shadowCameraNear;
			float shadowCameraFar;
		};
		uniform PointLightShadow pointLightShadows[ NUM_POINT_LIGHT_SHADOWS ];
	#endif
	float texture2DCompare( sampler2D depths, vec2 uv, float compare ) {
		float depth = unpackRGBAToDepth( texture2D( depths, uv ) );
		#ifdef USE_REVERSED_DEPTH_BUFFER
			return step( depth, compare );
		#else
			return step( compare, depth );
		#endif
	}
	vec2 texture2DDistribution( sampler2D shadow, vec2 uv ) {
		return unpackRGBATo2Half( texture2D( shadow, uv ) );
	}
	float VSMShadow( sampler2D shadow, vec2 uv, float compare ) {
		float occlusion = 1.0;
		vec2 distribution = texture2DDistribution( shadow, uv );
		#ifdef USE_REVERSED_DEPTH_BUFFER
			float hard_shadow = step( distribution.x, compare );
		#else
			float hard_shadow = step( compare, distribution.x );
		#endif
		if ( hard_shadow != 1.0 ) {
			float distance = compare - distribution.x;
			float variance = max( 0.00000, distribution.y * distribution.y );
			float softness_probability = variance / (variance + distance * distance );			softness_probability = clamp( ( softness_probability - 0.3 ) / ( 0.95 - 0.3 ), 0.0, 1.0 );			occlusion = clamp( max( hard_shadow, softness_probability ), 0.0, 1.0 );
		}
		return occlusion;
	}
	float getShadow( sampler2D shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord ) {
		float shadow = 1.0;
		shadowCoord.xyz /= shadowCoord.w;
		shadowCoord.z += shadowBias;
		bool inFrustum = shadowCoord.x >= 0.0 && shadowCoord.x <= 1.0 && shadowCoord.y >= 0.0 && shadowCoord.y <= 1.0;
		bool frustumTest = inFrustum && shadowCoord.z <= 1.0;
		if ( frustumTest ) {
		#if defined( SHADOWMAP_TYPE_PCF )
			vec2 texelSize = vec2( 1.0 ) / shadowMapSize;
			float dx0 = - texelSize.x * shadowRadius;
			float dy0 = - texelSize.y * shadowRadius;
			float dx1 = + texelSize.x * shadowRadius;
			float dy1 = + texelSize.y * shadowRadius;
			float dx2 = dx0 / 2.0;
			float dy2 = dy0 / 2.0;
			float dx3 = dx1 / 2.0;
			float dy3 = dy1 / 2.0;
			shadow = (
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx0, dy0 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( 0.0, dy0 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx1, dy0 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx2, dy2 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( 0.0, dy2 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx3, dy2 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx0, 0.0 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx2, 0.0 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy, shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx3, 0.0 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx1, 0.0 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx2, dy3 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( 0.0, dy3 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx3, dy3 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx0, dy1 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( 0.0, dy1 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, shadowCoord.xy + vec2( dx1, dy1 ), shadowCoord.z )
			) * ( 1.0 / 17.0 );
		#elif defined( SHADOWMAP_TYPE_PCF_SOFT )
			vec2 texelSize = vec2( 1.0 ) / shadowMapSize;
			float dx = texelSize.x;
			float dy = texelSize.y;
			vec2 uv = shadowCoord.xy;
			vec2 f = fract( uv * shadowMapSize + 0.5 );
			uv -= f * texelSize;
			shadow = (
				texture2DCompare( shadowMap, uv, shadowCoord.z ) +
				texture2DCompare( shadowMap, uv + vec2( dx, 0.0 ), shadowCoord.z ) +
				texture2DCompare( shadowMap, uv + vec2( 0.0, dy ), shadowCoord.z ) +
				texture2DCompare( shadowMap, uv + texelSize, shadowCoord.z ) +
				mix( texture2DCompare( shadowMap, uv + vec2( -dx, 0.0 ), shadowCoord.z ),
					 texture2DCompare( shadowMap, uv + vec2( 2.0 * dx, 0.0 ), shadowCoord.z ),
					 f.x ) +
				mix( texture2DCompare( shadowMap, uv + vec2( -dx, dy ), shadowCoord.z ),
					 texture2DCompare( shadowMap, uv + vec2( 2.0 * dx, dy ), shadowCoord.z ),
					 f.x ) +
				mix( texture2DCompare( shadowMap, uv + vec2( 0.0, -dy ), shadowCoord.z ),
					 texture2DCompare( shadowMap, uv + vec2( 0.0, 2.0 * dy ), shadowCoord.z ),
					 f.y ) +
				mix( texture2DCompare( shadowMap, uv + vec2( dx, -dy ), shadowCoord.z ),
					 texture2DCompare( shadowMap, uv + vec2( dx, 2.0 * dy ), shadowCoord.z ),
					 f.y ) +
				mix( mix( texture2DCompare( shadowMap, uv + vec2( -dx, -dy ), shadowCoord.z ),
						  texture2DCompare( shadowMap, uv + vec2( 2.0 * dx, -dy ), shadowCoord.z ),
						  f.x ),
					 mix( texture2DCompare( shadowMap, uv + vec2( -dx, 2.0 * dy ), shadowCoord.z ),
						  texture2DCompare( shadowMap, uv + vec2( 2.0 * dx, 2.0 * dy ), shadowCoord.z ),
						  f.x ),
					 f.y )
			) * ( 1.0 / 9.0 );
		#elif defined( SHADOWMAP_TYPE_VSM )
			shadow = VSMShadow( shadowMap, shadowCoord.xy, shadowCoord.z );
		#else
			shadow = texture2DCompare( shadowMap, shadowCoord.xy, shadowCoord.z );
		#endif
		}
		return mix( 1.0, shadow, shadowIntensity );
	}
	vec2 cubeToUV( vec3 v, float texelSizeY ) {
		vec3 absV = abs( v );
		float scaleToCube = 1.0 / max( absV.x, max( absV.y, absV.z ) );
		absV *= scaleToCube;
		v *= scaleToCube * ( 1.0 - 2.0 * texelSizeY );
		vec2 planar = v.xy;
		float almostATexel = 1.5 * texelSizeY;
		float almostOne = 1.0 - almostATexel;
		if ( absV.z >= almostOne ) {
			if ( v.z > 0.0 )
				planar.x = 4.0 - v.x;
		} else if ( absV.x >= almostOne ) {
			float signX = sign( v.x );
			planar.x = v.z * signX + 2.0 * signX;
		} else if ( absV.y >= almostOne ) {
			float signY = sign( v.y );
			planar.x = v.x + 2.0 * signY + 2.0;
			planar.y = v.z * signY - 2.0;
		}
		return vec2( 0.125, 0.25 ) * planar + vec2( 0.375, 0.75 );
	}
	float getPointShadow( sampler2D shadowMap, vec2 shadowMapSize, float shadowIntensity, float shadowBias, float shadowRadius, vec4 shadowCoord, float shadowCameraNear, float shadowCameraFar ) {
		float shadow = 1.0;
		vec3 lightToPosition = shadowCoord.xyz;
		
		float lightToPositionLength = length( lightToPosition );
		if ( lightToPositionLength - shadowCameraFar <= 0.0 && lightToPositionLength - shadowCameraNear >= 0.0 ) {
			float dp = ( lightToPositionLength - shadowCameraNear ) / ( shadowCameraFar - shadowCameraNear );			dp += shadowBias;
			vec3 bd3D = normalize( lightToPosition );
			vec2 texelSize = vec2( 1.0 ) / ( shadowMapSize * vec2( 4.0, 2.0 ) );
			#if defined( SHADOWMAP_TYPE_PCF ) || defined( SHADOWMAP_TYPE_PCF_SOFT ) || defined( SHADOWMAP_TYPE_VSM )
				vec2 offset = vec2( - 1, 1 ) * shadowRadius * texelSize.y;
				shadow = (
					texture2DCompare( shadowMap, cubeToUV( bd3D + offset.xyy, texelSize.y ), dp ) +
					texture2DCompare( shadowMap, cubeToUV( bd3D + offset.yyy, texelSize.y ), dp ) +
					texture2DCompare( shadowMap, cubeToUV( bd3D + offset.xyx, texelSize.y ), dp ) +
					texture2DCompare( shadowMap, cubeToUV( bd3D + offset.yyx, texelSize.y ), dp ) +
					texture2DCompare( shadowMap, cubeToUV( bd3D, texelSize.y ), dp ) +
					texture2DCompare( shadowMap, cubeToUV( bd3D + offset.xxy, texelSize.y ), dp ) +
					texture2DCompare( shadowMap, cubeToUV( bd3D + offset.yxy, texelSize.y ), dp ) +
					texture2DCompare( shadowMap, cubeToUV( bd3D + offset.xxx, texelSize.y ), dp ) +
					texture2DCompare( shadowMap, cubeToUV( bd3D + offset.yxx, texelSize.y ), dp )
				) * ( 1.0 / 9.0 );
			#else
				shadow = texture2DCompare( shadowMap, cubeToUV( bd3D, texelSize.y ), dp );
			#endif
		}
		return mix( 1.0, shadow, shadowIntensity );
	}
#endif`,Ul=`#if NUM_SPOT_LIGHT_COORDS > 0
	uniform mat4 spotLightMatrix[ NUM_SPOT_LIGHT_COORDS ];
	varying vec4 vSpotLightCoord[ NUM_SPOT_LIGHT_COORDS ];
#endif
#ifdef USE_SHADOWMAP
	#if NUM_DIR_LIGHT_SHADOWS > 0
		uniform mat4 directionalShadowMatrix[ NUM_DIR_LIGHT_SHADOWS ];
		varying vec4 vDirectionalShadowCoord[ NUM_DIR_LIGHT_SHADOWS ];
		struct DirectionalLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform DirectionalLightShadow directionalLightShadows[ NUM_DIR_LIGHT_SHADOWS ];
	#endif
	#if NUM_SPOT_LIGHT_SHADOWS > 0
		struct SpotLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
		};
		uniform SpotLightShadow spotLightShadows[ NUM_SPOT_LIGHT_SHADOWS ];
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
		uniform mat4 pointShadowMatrix[ NUM_POINT_LIGHT_SHADOWS ];
		varying vec4 vPointShadowCoord[ NUM_POINT_LIGHT_SHADOWS ];
		struct PointLightShadow {
			float shadowIntensity;
			float shadowBias;
			float shadowNormalBias;
			float shadowRadius;
			vec2 shadowMapSize;
			float shadowCameraNear;
			float shadowCameraFar;
		};
		uniform PointLightShadow pointLightShadows[ NUM_POINT_LIGHT_SHADOWS ];
	#endif
#endif`,yl=`#if ( defined( USE_SHADOWMAP ) && ( NUM_DIR_LIGHT_SHADOWS > 0 || NUM_POINT_LIGHT_SHADOWS > 0 ) ) || ( NUM_SPOT_LIGHT_COORDS > 0 )
	vec3 shadowWorldNormal = inverseTransformDirection( transformedNormal, viewMatrix );
	vec4 shadowWorldPosition;
#endif
#if defined( USE_SHADOWMAP )
	#if NUM_DIR_LIGHT_SHADOWS > 0
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_DIR_LIGHT_SHADOWS; i ++ ) {
			shadowWorldPosition = worldPosition + vec4( shadowWorldNormal * directionalLightShadows[ i ].shadowNormalBias, 0 );
			vDirectionalShadowCoord[ i ] = directionalShadowMatrix[ i ] * shadowWorldPosition;
		}
		#pragma unroll_loop_end
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
		#pragma unroll_loop_start
		for ( int i = 0; i < NUM_POINT_LIGHT_SHADOWS; i ++ ) {
			shadowWorldPosition = worldPosition + vec4( shadowWorldNormal * pointLightShadows[ i ].shadowNormalBias, 0 );
			vPointShadowCoord[ i ] = pointShadowMatrix[ i ] * shadowWorldPosition;
		}
		#pragma unroll_loop_end
	#endif
#endif
#if NUM_SPOT_LIGHT_COORDS > 0
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SPOT_LIGHT_COORDS; i ++ ) {
		shadowWorldPosition = worldPosition;
		#if ( defined( USE_SHADOWMAP ) && UNROLLED_LOOP_INDEX < NUM_SPOT_LIGHT_SHADOWS )
			shadowWorldPosition.xyz += shadowWorldNormal * spotLightShadows[ i ].shadowNormalBias;
		#endif
		vSpotLightCoord[ i ] = spotLightMatrix[ i ] * shadowWorldPosition;
	}
	#pragma unroll_loop_end
#endif`,Il=`float getShadowMask() {
	float shadow = 1.0;
	#ifdef USE_SHADOWMAP
	#if NUM_DIR_LIGHT_SHADOWS > 0
	DirectionalLightShadow directionalLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_DIR_LIGHT_SHADOWS; i ++ ) {
		directionalLight = directionalLightShadows[ i ];
		shadow *= receiveShadow ? getShadow( directionalShadowMap[ i ], directionalLight.shadowMapSize, directionalLight.shadowIntensity, directionalLight.shadowBias, directionalLight.shadowRadius, vDirectionalShadowCoord[ i ] ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#if NUM_SPOT_LIGHT_SHADOWS > 0
	SpotLightShadow spotLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_SPOT_LIGHT_SHADOWS; i ++ ) {
		spotLight = spotLightShadows[ i ];
		shadow *= receiveShadow ? getShadow( spotShadowMap[ i ], spotLight.shadowMapSize, spotLight.shadowIntensity, spotLight.shadowBias, spotLight.shadowRadius, vSpotLightCoord[ i ] ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#if NUM_POINT_LIGHT_SHADOWS > 0
	PointLightShadow pointLight;
	#pragma unroll_loop_start
	for ( int i = 0; i < NUM_POINT_LIGHT_SHADOWS; i ++ ) {
		pointLight = pointLightShadows[ i ];
		shadow *= receiveShadow ? getPointShadow( pointShadowMap[ i ], pointLight.shadowMapSize, pointLight.shadowIntensity, pointLight.shadowBias, pointLight.shadowRadius, vPointShadowCoord[ i ], pointLight.shadowCameraNear, pointLight.shadowCameraFar ) : 1.0;
	}
	#pragma unroll_loop_end
	#endif
	#endif
	return shadow;
}`,Nl=`#ifdef USE_SKINNING
	mat4 boneMatX = getBoneMatrix( skinIndex.x );
	mat4 boneMatY = getBoneMatrix( skinIndex.y );
	mat4 boneMatZ = getBoneMatrix( skinIndex.z );
	mat4 boneMatW = getBoneMatrix( skinIndex.w );
#endif`,Ol=`#ifdef USE_SKINNING
	uniform mat4 bindMatrix;
	uniform mat4 bindMatrixInverse;
	uniform highp sampler2D boneTexture;
	mat4 getBoneMatrix( const in float i ) {
		int size = textureSize( boneTexture, 0 ).x;
		int j = int( i ) * 4;
		int x = j % size;
		int y = j / size;
		vec4 v1 = texelFetch( boneTexture, ivec2( x, y ), 0 );
		vec4 v2 = texelFetch( boneTexture, ivec2( x + 1, y ), 0 );
		vec4 v3 = texelFetch( boneTexture, ivec2( x + 2, y ), 0 );
		vec4 v4 = texelFetch( boneTexture, ivec2( x + 3, y ), 0 );
		return mat4( v1, v2, v3, v4 );
	}
#endif`,Fl=`#ifdef USE_SKINNING
	vec4 skinVertex = bindMatrix * vec4( transformed, 1.0 );
	vec4 skinned = vec4( 0.0 );
	skinned += boneMatX * skinVertex * skinWeight.x;
	skinned += boneMatY * skinVertex * skinWeight.y;
	skinned += boneMatZ * skinVertex * skinWeight.z;
	skinned += boneMatW * skinVertex * skinWeight.w;
	transformed = ( bindMatrixInverse * skinned ).xyz;
#endif`,Bl=`#ifdef USE_SKINNING
	mat4 skinMatrix = mat4( 0.0 );
	skinMatrix += skinWeight.x * boneMatX;
	skinMatrix += skinWeight.y * boneMatY;
	skinMatrix += skinWeight.z * boneMatZ;
	skinMatrix += skinWeight.w * boneMatW;
	skinMatrix = bindMatrixInverse * skinMatrix * bindMatrix;
	objectNormal = vec4( skinMatrix * vec4( objectNormal, 0.0 ) ).xyz;
	#ifdef USE_TANGENT
		objectTangent = vec4( skinMatrix * vec4( objectTangent, 0.0 ) ).xyz;
	#endif
#endif`,Hl=`float specularStrength;
#ifdef USE_SPECULARMAP
	vec4 texelSpecular = texture2D( specularMap, vSpecularMapUv );
	specularStrength = texelSpecular.r;
#else
	specularStrength = 1.0;
#endif`,Gl=`#ifdef USE_SPECULARMAP
	uniform sampler2D specularMap;
#endif`,Vl=`#if defined( TONE_MAPPING )
	gl_FragColor.rgb = toneMapping( gl_FragColor.rgb );
#endif`,zl=`#ifndef saturate
#define saturate( a ) clamp( a, 0.0, 1.0 )
#endif
uniform float toneMappingExposure;
vec3 LinearToneMapping( vec3 color ) {
	return saturate( toneMappingExposure * color );
}
vec3 ReinhardToneMapping( vec3 color ) {
	color *= toneMappingExposure;
	return saturate( color / ( vec3( 1.0 ) + color ) );
}
vec3 CineonToneMapping( vec3 color ) {
	color *= toneMappingExposure;
	color = max( vec3( 0.0 ), color - 0.004 );
	return pow( ( color * ( 6.2 * color + 0.5 ) ) / ( color * ( 6.2 * color + 1.7 ) + 0.06 ), vec3( 2.2 ) );
}
vec3 RRTAndODTFit( vec3 v ) {
	vec3 a = v * ( v + 0.0245786 ) - 0.000090537;
	vec3 b = v * ( 0.983729 * v + 0.4329510 ) + 0.238081;
	return a / b;
}
vec3 ACESFilmicToneMapping( vec3 color ) {
	const mat3 ACESInputMat = mat3(
		vec3( 0.59719, 0.07600, 0.02840 ),		vec3( 0.35458, 0.90834, 0.13383 ),
		vec3( 0.04823, 0.01566, 0.83777 )
	);
	const mat3 ACESOutputMat = mat3(
		vec3(  1.60475, -0.10208, -0.00327 ),		vec3( -0.53108,  1.10813, -0.07276 ),
		vec3( -0.07367, -0.00605,  1.07602 )
	);
	color *= toneMappingExposure / 0.6;
	color = ACESInputMat * color;
	color = RRTAndODTFit( color );
	color = ACESOutputMat * color;
	return saturate( color );
}
const mat3 LINEAR_REC2020_TO_LINEAR_SRGB = mat3(
	vec3( 1.6605, - 0.1246, - 0.0182 ),
	vec3( - 0.5876, 1.1329, - 0.1006 ),
	vec3( - 0.0728, - 0.0083, 1.1187 )
);
const mat3 LINEAR_SRGB_TO_LINEAR_REC2020 = mat3(
	vec3( 0.6274, 0.0691, 0.0164 ),
	vec3( 0.3293, 0.9195, 0.0880 ),
	vec3( 0.0433, 0.0113, 0.8956 )
);
vec3 agxDefaultContrastApprox( vec3 x ) {
	vec3 x2 = x * x;
	vec3 x4 = x2 * x2;
	return + 15.5 * x4 * x2
		- 40.14 * x4 * x
		+ 31.96 * x4
		- 6.868 * x2 * x
		+ 0.4298 * x2
		+ 0.1191 * x
		- 0.00232;
}
vec3 AgXToneMapping( vec3 color ) {
	const mat3 AgXInsetMatrix = mat3(
		vec3( 0.856627153315983, 0.137318972929847, 0.11189821299995 ),
		vec3( 0.0951212405381588, 0.761241990602591, 0.0767994186031903 ),
		vec3( 0.0482516061458583, 0.101439036467562, 0.811302368396859 )
	);
	const mat3 AgXOutsetMatrix = mat3(
		vec3( 1.1271005818144368, - 0.1413297634984383, - 0.14132976349843826 ),
		vec3( - 0.11060664309660323, 1.157823702216272, - 0.11060664309660294 ),
		vec3( - 0.016493938717834573, - 0.016493938717834257, 1.2519364065950405 )
	);
	const float AgxMinEv = - 12.47393;	const float AgxMaxEv = 4.026069;
	color *= toneMappingExposure;
	color = LINEAR_SRGB_TO_LINEAR_REC2020 * color;
	color = AgXInsetMatrix * color;
	color = max( color, 1e-10 );	color = log2( color );
	color = ( color - AgxMinEv ) / ( AgxMaxEv - AgxMinEv );
	color = clamp( color, 0.0, 1.0 );
	color = agxDefaultContrastApprox( color );
	color = AgXOutsetMatrix * color;
	color = pow( max( vec3( 0.0 ), color ), vec3( 2.2 ) );
	color = LINEAR_REC2020_TO_LINEAR_SRGB * color;
	color = clamp( color, 0.0, 1.0 );
	return color;
}
vec3 NeutralToneMapping( vec3 color ) {
	const float StartCompression = 0.8 - 0.04;
	const float Desaturation = 0.15;
	color *= toneMappingExposure;
	float x = min( color.r, min( color.g, color.b ) );
	float offset = x < 0.08 ? x - 6.25 * x * x : 0.04;
	color -= offset;
	float peak = max( color.r, max( color.g, color.b ) );
	if ( peak < StartCompression ) return color;
	float d = 1. - StartCompression;
	float newPeak = 1. - d * d / ( peak + d - StartCompression );
	color *= newPeak / peak;
	float g = 1. - 1. / ( Desaturation * ( peak - newPeak ) + 1. );
	return mix( color, vec3( newPeak ), g );
}
vec3 CustomToneMapping( vec3 color ) { return color; }`,kl=`#ifdef USE_TRANSMISSION
	material.transmission = transmission;
	material.transmissionAlpha = 1.0;
	material.thickness = thickness;
	material.attenuationDistance = attenuationDistance;
	material.attenuationColor = attenuationColor;
	#ifdef USE_TRANSMISSIONMAP
		material.transmission *= texture2D( transmissionMap, vTransmissionMapUv ).r;
	#endif
	#ifdef USE_THICKNESSMAP
		material.thickness *= texture2D( thicknessMap, vThicknessMapUv ).g;
	#endif
	vec3 pos = vWorldPosition;
	vec3 v = normalize( cameraPosition - pos );
	vec3 n = inverseTransformDirection( normal, viewMatrix );
	vec4 transmitted = getIBLVolumeRefraction(
		n, v, material.roughness, material.diffuseColor, material.specularColor, material.specularF90,
		pos, modelMatrix, viewMatrix, projectionMatrix, material.dispersion, material.ior, material.thickness,
		material.attenuationColor, material.attenuationDistance );
	material.transmissionAlpha = mix( material.transmissionAlpha, transmitted.a, material.transmission );
	totalDiffuse = mix( totalDiffuse, transmitted.rgb, material.transmission );
#endif`,Wl=`#ifdef USE_TRANSMISSION
	uniform float transmission;
	uniform float thickness;
	uniform float attenuationDistance;
	uniform vec3 attenuationColor;
	#ifdef USE_TRANSMISSIONMAP
		uniform sampler2D transmissionMap;
	#endif
	#ifdef USE_THICKNESSMAP
		uniform sampler2D thicknessMap;
	#endif
	uniform vec2 transmissionSamplerSize;
	uniform sampler2D transmissionSamplerMap;
	uniform mat4 modelMatrix;
	uniform mat4 projectionMatrix;
	varying vec3 vWorldPosition;
	float w0( float a ) {
		return ( 1.0 / 6.0 ) * ( a * ( a * ( - a + 3.0 ) - 3.0 ) + 1.0 );
	}
	float w1( float a ) {
		return ( 1.0 / 6.0 ) * ( a *  a * ( 3.0 * a - 6.0 ) + 4.0 );
	}
	float w2( float a ){
		return ( 1.0 / 6.0 ) * ( a * ( a * ( - 3.0 * a + 3.0 ) + 3.0 ) + 1.0 );
	}
	float w3( float a ) {
		return ( 1.0 / 6.0 ) * ( a * a * a );
	}
	float g0( float a ) {
		return w0( a ) + w1( a );
	}
	float g1( float a ) {
		return w2( a ) + w3( a );
	}
	float h0( float a ) {
		return - 1.0 + w1( a ) / ( w0( a ) + w1( a ) );
	}
	float h1( float a ) {
		return 1.0 + w3( a ) / ( w2( a ) + w3( a ) );
	}
	vec4 bicubic( sampler2D tex, vec2 uv, vec4 texelSize, float lod ) {
		uv = uv * texelSize.zw + 0.5;
		vec2 iuv = floor( uv );
		vec2 fuv = fract( uv );
		float g0x = g0( fuv.x );
		float g1x = g1( fuv.x );
		float h0x = h0( fuv.x );
		float h1x = h1( fuv.x );
		float h0y = h0( fuv.y );
		float h1y = h1( fuv.y );
		vec2 p0 = ( vec2( iuv.x + h0x, iuv.y + h0y ) - 0.5 ) * texelSize.xy;
		vec2 p1 = ( vec2( iuv.x + h1x, iuv.y + h0y ) - 0.5 ) * texelSize.xy;
		vec2 p2 = ( vec2( iuv.x + h0x, iuv.y + h1y ) - 0.5 ) * texelSize.xy;
		vec2 p3 = ( vec2( iuv.x + h1x, iuv.y + h1y ) - 0.5 ) * texelSize.xy;
		return g0( fuv.y ) * ( g0x * textureLod( tex, p0, lod ) + g1x * textureLod( tex, p1, lod ) ) +
			g1( fuv.y ) * ( g0x * textureLod( tex, p2, lod ) + g1x * textureLod( tex, p3, lod ) );
	}
	vec4 textureBicubic( sampler2D sampler, vec2 uv, float lod ) {
		vec2 fLodSize = vec2( textureSize( sampler, int( lod ) ) );
		vec2 cLodSize = vec2( textureSize( sampler, int( lod + 1.0 ) ) );
		vec2 fLodSizeInv = 1.0 / fLodSize;
		vec2 cLodSizeInv = 1.0 / cLodSize;
		vec4 fSample = bicubic( sampler, uv, vec4( fLodSizeInv, fLodSize ), floor( lod ) );
		vec4 cSample = bicubic( sampler, uv, vec4( cLodSizeInv, cLodSize ), ceil( lod ) );
		return mix( fSample, cSample, fract( lod ) );
	}
	vec3 getVolumeTransmissionRay( const in vec3 n, const in vec3 v, const in float thickness, const in float ior, const in mat4 modelMatrix ) {
		vec3 refractionVector = refract( - v, normalize( n ), 1.0 / ior );
		vec3 modelScale;
		modelScale.x = length( vec3( modelMatrix[ 0 ].xyz ) );
		modelScale.y = length( vec3( modelMatrix[ 1 ].xyz ) );
		modelScale.z = length( vec3( modelMatrix[ 2 ].xyz ) );
		return normalize( refractionVector ) * thickness * modelScale;
	}
	float applyIorToRoughness( const in float roughness, const in float ior ) {
		return roughness * clamp( ior * 2.0 - 2.0, 0.0, 1.0 );
	}
	vec4 getTransmissionSample( const in vec2 fragCoord, const in float roughness, const in float ior ) {
		float lod = log2( transmissionSamplerSize.x ) * applyIorToRoughness( roughness, ior );
		return textureBicubic( transmissionSamplerMap, fragCoord.xy, lod );
	}
	vec3 volumeAttenuation( const in float transmissionDistance, const in vec3 attenuationColor, const in float attenuationDistance ) {
		if ( isinf( attenuationDistance ) ) {
			return vec3( 1.0 );
		} else {
			vec3 attenuationCoefficient = -log( attenuationColor ) / attenuationDistance;
			vec3 transmittance = exp( - attenuationCoefficient * transmissionDistance );			return transmittance;
		}
	}
	vec4 getIBLVolumeRefraction( const in vec3 n, const in vec3 v, const in float roughness, const in vec3 diffuseColor,
		const in vec3 specularColor, const in float specularF90, const in vec3 position, const in mat4 modelMatrix,
		const in mat4 viewMatrix, const in mat4 projMatrix, const in float dispersion, const in float ior, const in float thickness,
		const in vec3 attenuationColor, const in float attenuationDistance ) {
		vec4 transmittedLight;
		vec3 transmittance;
		#ifdef USE_DISPERSION
			float halfSpread = ( ior - 1.0 ) * 0.025 * dispersion;
			vec3 iors = vec3( ior - halfSpread, ior, ior + halfSpread );
			for ( int i = 0; i < 3; i ++ ) {
				vec3 transmissionRay = getVolumeTransmissionRay( n, v, thickness, iors[ i ], modelMatrix );
				vec3 refractedRayExit = position + transmissionRay;
				vec4 ndcPos = projMatrix * viewMatrix * vec4( refractedRayExit, 1.0 );
				vec2 refractionCoords = ndcPos.xy / ndcPos.w;
				refractionCoords += 1.0;
				refractionCoords /= 2.0;
				vec4 transmissionSample = getTransmissionSample( refractionCoords, roughness, iors[ i ] );
				transmittedLight[ i ] = transmissionSample[ i ];
				transmittedLight.a += transmissionSample.a;
				transmittance[ i ] = diffuseColor[ i ] * volumeAttenuation( length( transmissionRay ), attenuationColor, attenuationDistance )[ i ];
			}
			transmittedLight.a /= 3.0;
		#else
			vec3 transmissionRay = getVolumeTransmissionRay( n, v, thickness, ior, modelMatrix );
			vec3 refractedRayExit = position + transmissionRay;
			vec4 ndcPos = projMatrix * viewMatrix * vec4( refractedRayExit, 1.0 );
			vec2 refractionCoords = ndcPos.xy / ndcPos.w;
			refractionCoords += 1.0;
			refractionCoords /= 2.0;
			transmittedLight = getTransmissionSample( refractionCoords, roughness, ior );
			transmittance = diffuseColor * volumeAttenuation( length( transmissionRay ), attenuationColor, attenuationDistance );
		#endif
		vec3 attenuatedColor = transmittance * transmittedLight.rgb;
		vec3 F = EnvironmentBRDF( n, v, specularColor, specularF90, roughness );
		float transmittanceFactor = ( transmittance.r + transmittance.g + transmittance.b ) / 3.0;
		return vec4( ( 1.0 - F ) * attenuatedColor, 1.0 - ( 1.0 - transmittedLight.a ) * transmittanceFactor );
	}
#endif`,Xl=`#if defined( USE_UV ) || defined( USE_ANISOTROPY )
	varying vec2 vUv;
#endif
#ifdef USE_MAP
	varying vec2 vMapUv;
#endif
#ifdef USE_ALPHAMAP
	varying vec2 vAlphaMapUv;
#endif
#ifdef USE_LIGHTMAP
	varying vec2 vLightMapUv;
#endif
#ifdef USE_AOMAP
	varying vec2 vAoMapUv;
#endif
#ifdef USE_BUMPMAP
	varying vec2 vBumpMapUv;
#endif
#ifdef USE_NORMALMAP
	varying vec2 vNormalMapUv;
#endif
#ifdef USE_EMISSIVEMAP
	varying vec2 vEmissiveMapUv;
#endif
#ifdef USE_METALNESSMAP
	varying vec2 vMetalnessMapUv;
#endif
#ifdef USE_ROUGHNESSMAP
	varying vec2 vRoughnessMapUv;
#endif
#ifdef USE_ANISOTROPYMAP
	varying vec2 vAnisotropyMapUv;
#endif
#ifdef USE_CLEARCOATMAP
	varying vec2 vClearcoatMapUv;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	varying vec2 vClearcoatNormalMapUv;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	varying vec2 vClearcoatRoughnessMapUv;
#endif
#ifdef USE_IRIDESCENCEMAP
	varying vec2 vIridescenceMapUv;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	varying vec2 vIridescenceThicknessMapUv;
#endif
#ifdef USE_SHEEN_COLORMAP
	varying vec2 vSheenColorMapUv;
#endif
#ifdef USE_SHEEN_ROUGHNESSMAP
	varying vec2 vSheenRoughnessMapUv;
#endif
#ifdef USE_SPECULARMAP
	varying vec2 vSpecularMapUv;
#endif
#ifdef USE_SPECULAR_COLORMAP
	varying vec2 vSpecularColorMapUv;
#endif
#ifdef USE_SPECULAR_INTENSITYMAP
	varying vec2 vSpecularIntensityMapUv;
#endif
#ifdef USE_TRANSMISSIONMAP
	uniform mat3 transmissionMapTransform;
	varying vec2 vTransmissionMapUv;
#endif
#ifdef USE_THICKNESSMAP
	uniform mat3 thicknessMapTransform;
	varying vec2 vThicknessMapUv;
#endif`,Yl=`#if defined( USE_UV ) || defined( USE_ANISOTROPY )
	varying vec2 vUv;
#endif
#ifdef USE_MAP
	uniform mat3 mapTransform;
	varying vec2 vMapUv;
#endif
#ifdef USE_ALPHAMAP
	uniform mat3 alphaMapTransform;
	varying vec2 vAlphaMapUv;
#endif
#ifdef USE_LIGHTMAP
	uniform mat3 lightMapTransform;
	varying vec2 vLightMapUv;
#endif
#ifdef USE_AOMAP
	uniform mat3 aoMapTransform;
	varying vec2 vAoMapUv;
#endif
#ifdef USE_BUMPMAP
	uniform mat3 bumpMapTransform;
	varying vec2 vBumpMapUv;
#endif
#ifdef USE_NORMALMAP
	uniform mat3 normalMapTransform;
	varying vec2 vNormalMapUv;
#endif
#ifdef USE_DISPLACEMENTMAP
	uniform mat3 displacementMapTransform;
	varying vec2 vDisplacementMapUv;
#endif
#ifdef USE_EMISSIVEMAP
	uniform mat3 emissiveMapTransform;
	varying vec2 vEmissiveMapUv;
#endif
#ifdef USE_METALNESSMAP
	uniform mat3 metalnessMapTransform;
	varying vec2 vMetalnessMapUv;
#endif
#ifdef USE_ROUGHNESSMAP
	uniform mat3 roughnessMapTransform;
	varying vec2 vRoughnessMapUv;
#endif
#ifdef USE_ANISOTROPYMAP
	uniform mat3 anisotropyMapTransform;
	varying vec2 vAnisotropyMapUv;
#endif
#ifdef USE_CLEARCOATMAP
	uniform mat3 clearcoatMapTransform;
	varying vec2 vClearcoatMapUv;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	uniform mat3 clearcoatNormalMapTransform;
	varying vec2 vClearcoatNormalMapUv;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	uniform mat3 clearcoatRoughnessMapTransform;
	varying vec2 vClearcoatRoughnessMapUv;
#endif
#ifdef USE_SHEEN_COLORMAP
	uniform mat3 sheenColorMapTransform;
	varying vec2 vSheenColorMapUv;
#endif
#ifdef USE_SHEEN_ROUGHNESSMAP
	uniform mat3 sheenRoughnessMapTransform;
	varying vec2 vSheenRoughnessMapUv;
#endif
#ifdef USE_IRIDESCENCEMAP
	uniform mat3 iridescenceMapTransform;
	varying vec2 vIridescenceMapUv;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	uniform mat3 iridescenceThicknessMapTransform;
	varying vec2 vIridescenceThicknessMapUv;
#endif
#ifdef USE_SPECULARMAP
	uniform mat3 specularMapTransform;
	varying vec2 vSpecularMapUv;
#endif
#ifdef USE_SPECULAR_COLORMAP
	uniform mat3 specularColorMapTransform;
	varying vec2 vSpecularColorMapUv;
#endif
#ifdef USE_SPECULAR_INTENSITYMAP
	uniform mat3 specularIntensityMapTransform;
	varying vec2 vSpecularIntensityMapUv;
#endif
#ifdef USE_TRANSMISSIONMAP
	uniform mat3 transmissionMapTransform;
	varying vec2 vTransmissionMapUv;
#endif
#ifdef USE_THICKNESSMAP
	uniform mat3 thicknessMapTransform;
	varying vec2 vThicknessMapUv;
#endif`,Kl=`#if defined( USE_UV ) || defined( USE_ANISOTROPY )
	vUv = vec3( uv, 1 ).xy;
#endif
#ifdef USE_MAP
	vMapUv = ( mapTransform * vec3( MAP_UV, 1 ) ).xy;
#endif
#ifdef USE_ALPHAMAP
	vAlphaMapUv = ( alphaMapTransform * vec3( ALPHAMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_LIGHTMAP
	vLightMapUv = ( lightMapTransform * vec3( LIGHTMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_AOMAP
	vAoMapUv = ( aoMapTransform * vec3( AOMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_BUMPMAP
	vBumpMapUv = ( bumpMapTransform * vec3( BUMPMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_NORMALMAP
	vNormalMapUv = ( normalMapTransform * vec3( NORMALMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_DISPLACEMENTMAP
	vDisplacementMapUv = ( displacementMapTransform * vec3( DISPLACEMENTMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_EMISSIVEMAP
	vEmissiveMapUv = ( emissiveMapTransform * vec3( EMISSIVEMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_METALNESSMAP
	vMetalnessMapUv = ( metalnessMapTransform * vec3( METALNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_ROUGHNESSMAP
	vRoughnessMapUv = ( roughnessMapTransform * vec3( ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_ANISOTROPYMAP
	vAnisotropyMapUv = ( anisotropyMapTransform * vec3( ANISOTROPYMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_CLEARCOATMAP
	vClearcoatMapUv = ( clearcoatMapTransform * vec3( CLEARCOATMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_CLEARCOAT_NORMALMAP
	vClearcoatNormalMapUv = ( clearcoatNormalMapTransform * vec3( CLEARCOAT_NORMALMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_CLEARCOAT_ROUGHNESSMAP
	vClearcoatRoughnessMapUv = ( clearcoatRoughnessMapTransform * vec3( CLEARCOAT_ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_IRIDESCENCEMAP
	vIridescenceMapUv = ( iridescenceMapTransform * vec3( IRIDESCENCEMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_IRIDESCENCE_THICKNESSMAP
	vIridescenceThicknessMapUv = ( iridescenceThicknessMapTransform * vec3( IRIDESCENCE_THICKNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SHEEN_COLORMAP
	vSheenColorMapUv = ( sheenColorMapTransform * vec3( SHEEN_COLORMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SHEEN_ROUGHNESSMAP
	vSheenRoughnessMapUv = ( sheenRoughnessMapTransform * vec3( SHEEN_ROUGHNESSMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SPECULARMAP
	vSpecularMapUv = ( specularMapTransform * vec3( SPECULARMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SPECULAR_COLORMAP
	vSpecularColorMapUv = ( specularColorMapTransform * vec3( SPECULAR_COLORMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_SPECULAR_INTENSITYMAP
	vSpecularIntensityMapUv = ( specularIntensityMapTransform * vec3( SPECULAR_INTENSITYMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_TRANSMISSIONMAP
	vTransmissionMapUv = ( transmissionMapTransform * vec3( TRANSMISSIONMAP_UV, 1 ) ).xy;
#endif
#ifdef USE_THICKNESSMAP
	vThicknessMapUv = ( thicknessMapTransform * vec3( THICKNESSMAP_UV, 1 ) ).xy;
#endif`,ql=`#if defined( USE_ENVMAP ) || defined( DISTANCE ) || defined ( USE_SHADOWMAP ) || defined ( USE_TRANSMISSION ) || NUM_SPOT_LIGHT_COORDS > 0
	vec4 worldPosition = vec4( transformed, 1.0 );
	#ifdef USE_BATCHING
		worldPosition = batchingMatrix * worldPosition;
	#endif
	#ifdef USE_INSTANCING
		worldPosition = instanceMatrix * worldPosition;
	#endif
	worldPosition = modelMatrix * worldPosition;
#endif`;const Zl=`varying vec2 vUv;
uniform mat3 uvTransform;
void main() {
	vUv = ( uvTransform * vec3( uv, 1 ) ).xy;
	gl_Position = vec4( position.xy, 1.0, 1.0 );
}`,jl=`uniform sampler2D t2D;
uniform float backgroundIntensity;
varying vec2 vUv;
void main() {
	vec4 texColor = texture2D( t2D, vUv );
	#ifdef DECODE_VIDEO_TEXTURE
		texColor = vec4( mix( pow( texColor.rgb * 0.9478672986 + vec3( 0.0521327014 ), vec3( 2.4 ) ), texColor.rgb * 0.0773993808, vec3( lessThanEqual( texColor.rgb, vec3( 0.04045 ) ) ) ), texColor.w );
	#endif
	texColor.rgb *= backgroundIntensity;
	gl_FragColor = texColor;
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,$l=`varying vec3 vWorldDirection;
#include <common>
void main() {
	vWorldDirection = transformDirection( position, modelMatrix );
	#include <begin_vertex>
	#include <project_vertex>
	gl_Position.z = gl_Position.w;
}`,Ql=`#ifdef ENVMAP_TYPE_CUBE
	uniform samplerCube envMap;
#elif defined( ENVMAP_TYPE_CUBE_UV )
	uniform sampler2D envMap;
#endif
uniform float flipEnvMap;
uniform float backgroundBlurriness;
uniform float backgroundIntensity;
uniform mat3 backgroundRotation;
varying vec3 vWorldDirection;
#include <cube_uv_reflection_fragment>
void main() {
	#ifdef ENVMAP_TYPE_CUBE
		vec4 texColor = textureCube( envMap, backgroundRotation * vec3( flipEnvMap * vWorldDirection.x, vWorldDirection.yz ) );
	#elif defined( ENVMAP_TYPE_CUBE_UV )
		vec4 texColor = textureCubeUV( envMap, backgroundRotation * vWorldDirection, backgroundBlurriness );
	#else
		vec4 texColor = vec4( 0.0, 0.0, 0.0, 1.0 );
	#endif
	texColor.rgb *= backgroundIntensity;
	gl_FragColor = texColor;
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,Jl=`varying vec3 vWorldDirection;
#include <common>
void main() {
	vWorldDirection = transformDirection( position, modelMatrix );
	#include <begin_vertex>
	#include <project_vertex>
	gl_Position.z = gl_Position.w;
}`,ec=`uniform samplerCube tCube;
uniform float tFlip;
uniform float opacity;
varying vec3 vWorldDirection;
void main() {
	vec4 texColor = textureCube( tCube, vec3( tFlip * vWorldDirection.x, vWorldDirection.yz ) );
	gl_FragColor = texColor;
	gl_FragColor.a *= opacity;
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,tc=`#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
varying vec2 vHighPrecisionZW;
void main() {
	#include <uv_vertex>
	#include <batching_vertex>
	#include <skinbase_vertex>
	#include <morphinstance_vertex>
	#ifdef USE_DISPLACEMENTMAP
		#include <beginnormal_vertex>
		#include <morphnormal_vertex>
		#include <skinnormal_vertex>
	#endif
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vHighPrecisionZW = gl_Position.zw;
}`,nc=`#if DEPTH_PACKING == 3200
	uniform float opacity;
#endif
#include <common>
#include <packing>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
varying vec2 vHighPrecisionZW;
void main() {
	vec4 diffuseColor = vec4( 1.0 );
	#include <clipping_planes_fragment>
	#if DEPTH_PACKING == 3200
		diffuseColor.a = opacity;
	#endif
	#include <map_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <logdepthbuf_fragment>
	#ifdef USE_REVERSED_DEPTH_BUFFER
		float fragCoordZ = vHighPrecisionZW[ 0 ] / vHighPrecisionZW[ 1 ];
	#else
		float fragCoordZ = 0.5 * vHighPrecisionZW[ 0 ] / vHighPrecisionZW[ 1 ] + 0.5;
	#endif
	#if DEPTH_PACKING == 3200
		gl_FragColor = vec4( vec3( 1.0 - fragCoordZ ), opacity );
	#elif DEPTH_PACKING == 3201
		gl_FragColor = packDepthToRGBA( fragCoordZ );
	#elif DEPTH_PACKING == 3202
		gl_FragColor = vec4( packDepthToRGB( fragCoordZ ), 1.0 );
	#elif DEPTH_PACKING == 3203
		gl_FragColor = vec4( packDepthToRG( fragCoordZ ), 0.0, 1.0 );
	#endif
}`,ic=`#define DISTANCE
varying vec3 vWorldPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <batching_vertex>
	#include <skinbase_vertex>
	#include <morphinstance_vertex>
	#ifdef USE_DISPLACEMENTMAP
		#include <beginnormal_vertex>
		#include <morphnormal_vertex>
		#include <skinnormal_vertex>
	#endif
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <worldpos_vertex>
	#include <clipping_planes_vertex>
	vWorldPosition = worldPosition.xyz;
}`,rc=`#define DISTANCE
uniform vec3 referencePosition;
uniform float nearDistance;
uniform float farDistance;
varying vec3 vWorldPosition;
#include <common>
#include <packing>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <clipping_planes_pars_fragment>
void main () {
	vec4 diffuseColor = vec4( 1.0 );
	#include <clipping_planes_fragment>
	#include <map_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	float dist = length( vWorldPosition - referencePosition );
	dist = ( dist - nearDistance ) / ( farDistance - nearDistance );
	dist = saturate( dist );
	gl_FragColor = packDepthToRGBA( dist );
}`,ac=`varying vec3 vWorldDirection;
#include <common>
void main() {
	vWorldDirection = transformDirection( position, modelMatrix );
	#include <begin_vertex>
	#include <project_vertex>
}`,oc=`uniform sampler2D tEquirect;
varying vec3 vWorldDirection;
#include <common>
void main() {
	vec3 direction = normalize( vWorldDirection );
	vec2 sampleUV = equirectUv( direction );
	gl_FragColor = texture2D( tEquirect, sampleUV );
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
}`,sc=`uniform float scale;
attribute float lineDistance;
varying float vLineDistance;
#include <common>
#include <uv_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	vLineDistance = scale * lineDistance;
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
}`,lc=`uniform vec3 diffuse;
uniform float opacity;
uniform float dashSize;
uniform float totalSize;
varying float vLineDistance;
#include <common>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	if ( mod( vLineDistance, totalSize ) > dashSize ) {
		discard;
	}
	vec3 outgoingLight = vec3( 0.0 );
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	outgoingLight = diffuseColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
}`,cc=`#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <envmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#if defined ( USE_ENVMAP ) || defined ( USE_SKINNING )
		#include <beginnormal_vertex>
		#include <morphnormal_vertex>
		#include <skinbase_vertex>
		#include <skinnormal_vertex>
		#include <defaultnormal_vertex>
	#endif
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <worldpos_vertex>
	#include <envmap_vertex>
	#include <fog_vertex>
}`,fc=`uniform vec3 diffuse;
uniform float opacity;
#ifndef FLAT_SHADED
	varying vec3 vNormal;
#endif
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_pars_fragment>
#include <fog_pars_fragment>
#include <specularmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <specularmap_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	#ifdef USE_LIGHTMAP
		vec4 lightMapTexel = texture2D( lightMap, vLightMapUv );
		reflectedLight.indirectDiffuse += lightMapTexel.rgb * lightMapIntensity * RECIPROCAL_PI;
	#else
		reflectedLight.indirectDiffuse += vec3( 1.0 );
	#endif
	#include <aomap_fragment>
	reflectedLight.indirectDiffuse *= diffuseColor.rgb;
	vec3 outgoingLight = reflectedLight.indirectDiffuse;
	#include <envmap_fragment>
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,dc=`#define LAMBERT
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <envmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <envmap_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,uc=`#define LAMBERT
uniform vec3 diffuse;
uniform vec3 emissive;
uniform float opacity;
#include <common>
#include <packing>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_pars_fragment>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_lambert_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <specularmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <specularmap_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_lambert_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + totalEmissiveRadiance;
	#include <envmap_fragment>
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,pc=`#define MATCAP
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <color_pars_vertex>
#include <displacementmap_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
	vViewPosition = - mvPosition.xyz;
}`,hc=`#define MATCAP
uniform vec3 diffuse;
uniform float opacity;
uniform sampler2D matcap;
varying vec3 vViewPosition;
#include <common>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <fog_pars_fragment>
#include <normal_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	vec3 viewDir = normalize( vViewPosition );
	vec3 x = normalize( vec3( viewDir.z, 0.0, - viewDir.x ) );
	vec3 y = cross( viewDir, x );
	vec2 uv = vec2( dot( x, normal ), dot( y, normal ) ) * 0.495 + 0.5;
	#ifdef USE_MATCAP
		vec4 matcapColor = texture2D( matcap, uv );
	#else
		vec4 matcapColor = vec4( vec3( mix( 0.2, 0.8, uv.y ) ), 1.0 );
	#endif
	vec3 outgoingLight = diffuseColor.rgb * matcapColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,mc=`#define NORMAL
#if defined( FLAT_SHADED ) || defined( USE_BUMPMAP ) || defined( USE_NORMALMAP_TANGENTSPACE )
	varying vec3 vViewPosition;
#endif
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphinstance_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
#if defined( FLAT_SHADED ) || defined( USE_BUMPMAP ) || defined( USE_NORMALMAP_TANGENTSPACE )
	vViewPosition = - mvPosition.xyz;
#endif
}`,_c=`#define NORMAL
uniform float opacity;
#if defined( FLAT_SHADED ) || defined( USE_BUMPMAP ) || defined( USE_NORMALMAP_TANGENTSPACE )
	varying vec3 vViewPosition;
#endif
#include <packing>
#include <uv_pars_fragment>
#include <normal_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( 0.0, 0.0, 0.0, opacity );
	#include <clipping_planes_fragment>
	#include <logdepthbuf_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	gl_FragColor = vec4( packNormalToRGB( normal ), diffuseColor.a );
	#ifdef OPAQUE
		gl_FragColor.a = 1.0;
	#endif
}`,gc=`#define PHONG
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <envmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphinstance_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <envmap_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,vc=`#define PHONG
uniform vec3 diffuse;
uniform vec3 emissive;
uniform vec3 specular;
uniform float shininess;
uniform float opacity;
#include <common>
#include <packing>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_pars_fragment>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_phong_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <specularmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <specularmap_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_phong_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + reflectedLight.directSpecular + reflectedLight.indirectSpecular + totalEmissiveRadiance;
	#include <envmap_fragment>
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,Sc=`#define STANDARD
varying vec3 vViewPosition;
#ifdef USE_TRANSMISSION
	varying vec3 vWorldPosition;
#endif
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
#ifdef USE_TRANSMISSION
	vWorldPosition = worldPosition.xyz;
#endif
}`,Ec=`#define STANDARD
#ifdef PHYSICAL
	#define IOR
	#define USE_SPECULAR
#endif
uniform vec3 diffuse;
uniform vec3 emissive;
uniform float roughness;
uniform float metalness;
uniform float opacity;
#ifdef IOR
	uniform float ior;
#endif
#ifdef USE_SPECULAR
	uniform float specularIntensity;
	uniform vec3 specularColor;
	#ifdef USE_SPECULAR_COLORMAP
		uniform sampler2D specularColorMap;
	#endif
	#ifdef USE_SPECULAR_INTENSITYMAP
		uniform sampler2D specularIntensityMap;
	#endif
#endif
#ifdef USE_CLEARCOAT
	uniform float clearcoat;
	uniform float clearcoatRoughness;
#endif
#ifdef USE_DISPERSION
	uniform float dispersion;
#endif
#ifdef USE_IRIDESCENCE
	uniform float iridescence;
	uniform float iridescenceIOR;
	uniform float iridescenceThicknessMinimum;
	uniform float iridescenceThicknessMaximum;
#endif
#ifdef USE_SHEEN
	uniform vec3 sheenColor;
	uniform float sheenRoughness;
	#ifdef USE_SHEEN_COLORMAP
		uniform sampler2D sheenColorMap;
	#endif
	#ifdef USE_SHEEN_ROUGHNESSMAP
		uniform sampler2D sheenRoughnessMap;
	#endif
#endif
#ifdef USE_ANISOTROPY
	uniform vec2 anisotropyVector;
	#ifdef USE_ANISOTROPYMAP
		uniform sampler2D anisotropyMap;
	#endif
#endif
varying vec3 vViewPosition;
#include <common>
#include <packing>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <iridescence_fragment>
#include <cube_uv_reflection_fragment>
#include <envmap_common_pars_fragment>
#include <envmap_physical_pars_fragment>
#include <fog_pars_fragment>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_physical_pars_fragment>
#include <transmission_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <clearcoat_pars_fragment>
#include <iridescence_pars_fragment>
#include <roughnessmap_pars_fragment>
#include <metalnessmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <roughnessmap_fragment>
	#include <metalnessmap_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <clearcoat_normal_fragment_begin>
	#include <clearcoat_normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_physical_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 totalDiffuse = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse;
	vec3 totalSpecular = reflectedLight.directSpecular + reflectedLight.indirectSpecular;
	#include <transmission_fragment>
	vec3 outgoingLight = totalDiffuse + totalSpecular + totalEmissiveRadiance;
	#ifdef USE_SHEEN
		float sheenEnergyComp = 1.0 - 0.157 * max3( material.sheenColor );
		outgoingLight = outgoingLight * sheenEnergyComp + sheenSpecularDirect + sheenSpecularIndirect;
	#endif
	#ifdef USE_CLEARCOAT
		float dotNVcc = saturate( dot( geometryClearcoatNormal, geometryViewDir ) );
		vec3 Fcc = F_Schlick( material.clearcoatF0, material.clearcoatF90, dotNVcc );
		outgoingLight = outgoingLight * ( 1.0 - material.clearcoat * Fcc ) + ( clearcoatSpecularDirect + clearcoatSpecularIndirect ) * material.clearcoat;
	#endif
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,Mc=`#define TOON
varying vec3 vViewPosition;
#include <common>
#include <batching_pars_vertex>
#include <uv_pars_vertex>
#include <displacementmap_pars_vertex>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <normal_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <shadowmap_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <normal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <displacementmap_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	vViewPosition = - mvPosition.xyz;
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,Tc=`#define TOON
uniform vec3 diffuse;
uniform vec3 emissive;
uniform float opacity;
#include <common>
#include <packing>
#include <dithering_pars_fragment>
#include <color_pars_fragment>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <aomap_pars_fragment>
#include <lightmap_pars_fragment>
#include <emissivemap_pars_fragment>
#include <gradientmap_pars_fragment>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <normal_pars_fragment>
#include <lights_toon_pars_fragment>
#include <shadowmap_pars_fragment>
#include <bumpmap_pars_fragment>
#include <normalmap_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	ReflectedLight reflectedLight = ReflectedLight( vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ), vec3( 0.0 ) );
	vec3 totalEmissiveRadiance = emissive;
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <color_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	#include <normal_fragment_begin>
	#include <normal_fragment_maps>
	#include <emissivemap_fragment>
	#include <lights_toon_fragment>
	#include <lights_fragment_begin>
	#include <lights_fragment_maps>
	#include <lights_fragment_end>
	#include <aomap_fragment>
	vec3 outgoingLight = reflectedLight.directDiffuse + reflectedLight.indirectDiffuse + totalEmissiveRadiance;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
	#include <dithering_fragment>
}`,xc=`uniform float size;
uniform float scale;
#include <common>
#include <color_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
#ifdef USE_POINTS_UV
	varying vec2 vUv;
	uniform mat3 uvTransform;
#endif
void main() {
	#ifdef USE_POINTS_UV
		vUv = ( uvTransform * vec3( uv, 1 ) ).xy;
	#endif
	#include <color_vertex>
	#include <morphinstance_vertex>
	#include <morphcolor_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <project_vertex>
	gl_PointSize = size;
	#ifdef USE_SIZEATTENUATION
		bool isPerspective = isPerspectiveMatrix( projectionMatrix );
		if ( isPerspective ) gl_PointSize *= ( scale / - mvPosition.z );
	#endif
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <worldpos_vertex>
	#include <fog_vertex>
}`,Ac=`uniform vec3 diffuse;
uniform float opacity;
#include <common>
#include <color_pars_fragment>
#include <map_particle_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	vec3 outgoingLight = vec3( 0.0 );
	#include <logdepthbuf_fragment>
	#include <map_particle_fragment>
	#include <color_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	outgoingLight = diffuseColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
	#include <premultiplied_alpha_fragment>
}`,Rc=`#include <common>
#include <batching_pars_vertex>
#include <fog_pars_vertex>
#include <morphtarget_pars_vertex>
#include <skinning_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <shadowmap_pars_vertex>
void main() {
	#include <batching_vertex>
	#include <beginnormal_vertex>
	#include <morphinstance_vertex>
	#include <morphnormal_vertex>
	#include <skinbase_vertex>
	#include <skinnormal_vertex>
	#include <defaultnormal_vertex>
	#include <begin_vertex>
	#include <morphtarget_vertex>
	#include <skinning_vertex>
	#include <project_vertex>
	#include <logdepthbuf_vertex>
	#include <worldpos_vertex>
	#include <shadowmap_vertex>
	#include <fog_vertex>
}`,bc=`uniform vec3 color;
uniform float opacity;
#include <common>
#include <packing>
#include <fog_pars_fragment>
#include <bsdfs>
#include <lights_pars_begin>
#include <logdepthbuf_pars_fragment>
#include <shadowmap_pars_fragment>
#include <shadowmask_pars_fragment>
void main() {
	#include <logdepthbuf_fragment>
	gl_FragColor = vec4( color, opacity * ( 1.0 - getShadowMask() ) );
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
}`,Cc=`uniform float rotation;
uniform vec2 center;
#include <common>
#include <uv_pars_vertex>
#include <fog_pars_vertex>
#include <logdepthbuf_pars_vertex>
#include <clipping_planes_pars_vertex>
void main() {
	#include <uv_vertex>
	vec4 mvPosition = modelViewMatrix[ 3 ];
	vec2 scale = vec2( length( modelMatrix[ 0 ].xyz ), length( modelMatrix[ 1 ].xyz ) );
	#ifndef USE_SIZEATTENUATION
		bool isPerspective = isPerspectiveMatrix( projectionMatrix );
		if ( isPerspective ) scale *= - mvPosition.z;
	#endif
	vec2 alignedPosition = ( position.xy - ( center - vec2( 0.5 ) ) ) * scale;
	vec2 rotatedPosition;
	rotatedPosition.x = cos( rotation ) * alignedPosition.x - sin( rotation ) * alignedPosition.y;
	rotatedPosition.y = sin( rotation ) * alignedPosition.x + cos( rotation ) * alignedPosition.y;
	mvPosition.xy += rotatedPosition;
	gl_Position = projectionMatrix * mvPosition;
	#include <logdepthbuf_vertex>
	#include <clipping_planes_vertex>
	#include <fog_vertex>
}`,Pc=`uniform vec3 diffuse;
uniform float opacity;
#include <common>
#include <uv_pars_fragment>
#include <map_pars_fragment>
#include <alphamap_pars_fragment>
#include <alphatest_pars_fragment>
#include <alphahash_pars_fragment>
#include <fog_pars_fragment>
#include <logdepthbuf_pars_fragment>
#include <clipping_planes_pars_fragment>
void main() {
	vec4 diffuseColor = vec4( diffuse, opacity );
	#include <clipping_planes_fragment>
	vec3 outgoingLight = vec3( 0.0 );
	#include <logdepthbuf_fragment>
	#include <map_fragment>
	#include <alphamap_fragment>
	#include <alphatest_fragment>
	#include <alphahash_fragment>
	outgoingLight = diffuseColor.rgb;
	#include <opaque_fragment>
	#include <tonemapping_fragment>
	#include <colorspace_fragment>
	#include <fog_fragment>
}`,Ie={alphahash_fragment:jo,alphahash_pars_fragment:$o,alphamap_fragment:Qo,alphamap_pars_fragment:Jo,alphatest_fragment:es,alphatest_pars_fragment:ts,aomap_fragment:ns,aomap_pars_fragment:is,batching_pars_vertex:rs,batching_vertex:as,begin_vertex:os,beginnormal_vertex:ss,bsdfs:ls,iridescence_fragment:cs,bumpmap_pars_fragment:fs,clipping_planes_fragment:ds,clipping_planes_pars_fragment:us,clipping_planes_pars_vertex:ps,clipping_planes_vertex:hs,color_fragment:ms,color_pars_fragment:_s,color_pars_vertex:gs,color_vertex:vs,common:Ss,cube_uv_reflection_fragment:Es,defaultnormal_vertex:Ms,displacementmap_pars_vertex:Ts,displacementmap_vertex:xs,emissivemap_fragment:As,emissivemap_pars_fragment:Rs,colorspace_fragment:bs,colorspace_pars_fragment:Cs,envmap_fragment:Ps,envmap_common_pars_fragment:ws,envmap_pars_fragment:Ds,envmap_pars_vertex:Ls,envmap_physical_pars_fragment:zs,envmap_vertex:Us,fog_vertex:ys,fog_pars_vertex:Is,fog_fragment:Ns,fog_pars_fragment:Os,gradientmap_pars_fragment:Fs,lightmap_pars_fragment:Bs,lights_lambert_fragment:Hs,lights_lambert_pars_fragment:Gs,lights_pars_begin:Vs,lights_toon_fragment:ks,lights_toon_pars_fragment:Ws,lights_phong_fragment:Xs,lights_phong_pars_fragment:Ys,lights_physical_fragment:Ks,lights_physical_pars_fragment:qs,lights_fragment_begin:Zs,lights_fragment_maps:js,lights_fragment_end:$s,logdepthbuf_fragment:Qs,logdepthbuf_pars_fragment:Js,logdepthbuf_pars_vertex:el,logdepthbuf_vertex:tl,map_fragment:nl,map_pars_fragment:il,map_particle_fragment:rl,map_particle_pars_fragment:al,metalnessmap_fragment:ol,metalnessmap_pars_fragment:sl,morphinstance_vertex:ll,morphcolor_vertex:cl,morphnormal_vertex:fl,morphtarget_pars_vertex:dl,morphtarget_vertex:ul,normal_fragment_begin:pl,normal_fragment_maps:hl,normal_pars_fragment:ml,normal_pars_vertex:_l,normal_vertex:gl,normalmap_pars_fragment:vl,clearcoat_normal_fragment_begin:Sl,clearcoat_normal_fragment_maps:El,clearcoat_pars_fragment:Ml,iridescence_pars_fragment:Tl,opaque_fragment:xl,packing:Al,premultiplied_alpha_fragment:Rl,project_vertex:bl,dithering_fragment:Cl,dithering_pars_fragment:Pl,roughnessmap_fragment:wl,roughnessmap_pars_fragment:Dl,shadowmap_pars_fragment:Ll,shadowmap_pars_vertex:Ul,shadowmap_vertex:yl,shadowmask_pars_fragment:Il,skinbase_vertex:Nl,skinning_pars_vertex:Ol,skinning_vertex:Fl,skinnormal_vertex:Bl,specularmap_fragment:Hl,specularmap_pars_fragment:Gl,tonemapping_fragment:Vl,tonemapping_pars_fragment:zl,transmission_fragment:kl,transmission_pars_fragment:Wl,uv_pars_fragment:Xl,uv_pars_vertex:Yl,uv_vertex:Kl,worldpos_vertex:ql,background_vert:Zl,background_frag:jl,backgroundCube_vert:$l,backgroundCube_frag:Ql,cube_vert:Jl,cube_frag:ec,depth_vert:tc,depth_frag:nc,distanceRGBA_vert:ic,distanceRGBA_frag:rc,equirect_vert:ac,equirect_frag:oc,linedashed_vert:sc,linedashed_frag:lc,meshbasic_vert:cc,meshbasic_frag:fc,meshlambert_vert:dc,meshlambert_frag:uc,meshmatcap_vert:pc,meshmatcap_frag:hc,meshnormal_vert:mc,meshnormal_frag:_c,meshphong_vert:gc,meshphong_frag:vc,meshphysical_vert:Sc,meshphysical_frag:Ec,meshtoon_vert:Mc,meshtoon_frag:Tc,points_vert:xc,points_frag:Ac,shadow_vert:Rc,shadow_frag:bc,sprite_vert:Cc,sprite_frag:Pc},ne={common:{diffuse:{value:new Ze(16777215)},opacity:{value:1},map:{value:null},mapTransform:{value:new Be},alphaMap:{value:null},alphaMapTransform:{value:new Be},alphaTest:{value:0}},specularmap:{specularMap:{value:null},specularMapTransform:{value:new Be}},envmap:{envMap:{value:null},envMapRotation:{value:new Be},flipEnvMap:{value:-1},reflectivity:{value:1},ior:{value:1.5},refractionRatio:{value:.98}},aomap:{aoMap:{value:null},aoMapIntensity:{value:1},aoMapTransform:{value:new Be}},lightmap:{lightMap:{value:null},lightMapIntensity:{value:1},lightMapTransform:{value:new Be}},bumpmap:{bumpMap:{value:null},bumpMapTransform:{value:new Be},bumpScale:{value:1}},normalmap:{normalMap:{value:null},normalMapTransform:{value:new Be},normalScale:{value:new Ye(1,1)}},displacementmap:{displacementMap:{value:null},displacementMapTransform:{value:new Be},displacementScale:{value:1},displacementBias:{value:0}},emissivemap:{emissiveMap:{value:null},emissiveMapTransform:{value:new Be}},metalnessmap:{metalnessMap:{value:null},metalnessMapTransform:{value:new Be}},roughnessmap:{roughnessMap:{value:null},roughnessMapTransform:{value:new Be}},gradientmap:{gradientMap:{value:null}},fog:{fogDensity:{value:25e-5},fogNear:{value:1},fogFar:{value:2e3},fogColor:{value:new Ze(16777215)}},lights:{ambientLightColor:{value:[]},lightProbe:{value:[]},directionalLights:{value:[],properties:{direction:{},color:{}}},directionalLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{}}},directionalShadowMap:{value:[]},directionalShadowMatrix:{value:[]},spotLights:{value:[],properties:{color:{},position:{},direction:{},distance:{},coneCos:{},penumbraCos:{},decay:{}}},spotLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{}}},spotLightMap:{value:[]},spotShadowMap:{value:[]},spotLightMatrix:{value:[]},pointLights:{value:[],properties:{color:{},position:{},decay:{},distance:{}}},pointLightShadows:{value:[],properties:{shadowIntensity:1,shadowBias:{},shadowNormalBias:{},shadowRadius:{},shadowMapSize:{},shadowCameraNear:{},shadowCameraFar:{}}},pointShadowMap:{value:[]},pointShadowMatrix:{value:[]},hemisphereLights:{value:[],properties:{direction:{},skyColor:{},groundColor:{}}},rectAreaLights:{value:[],properties:{color:{},position:{},width:{},height:{}}},ltc_1:{value:null},ltc_2:{value:null}},points:{diffuse:{value:new Ze(16777215)},opacity:{value:1},size:{value:1},scale:{value:1},map:{value:null},alphaMap:{value:null},alphaMapTransform:{value:new Be},alphaTest:{value:0},uvTransform:{value:new Be}},sprite:{diffuse:{value:new Ze(16777215)},opacity:{value:1},center:{value:new Ye(.5,.5)},rotation:{value:0},map:{value:null},mapTransform:{value:new Be},alphaMap:{value:null},alphaMapTransform:{value:new Be},alphaTest:{value:0}}},St={basic:{uniforms:vt([ne.common,ne.specularmap,ne.envmap,ne.aomap,ne.lightmap,ne.fog]),vertexShader:Ie.meshbasic_vert,fragmentShader:Ie.meshbasic_frag},lambert:{uniforms:vt([ne.common,ne.specularmap,ne.envmap,ne.aomap,ne.lightmap,ne.emissivemap,ne.bumpmap,ne.normalmap,ne.displacementmap,ne.fog,ne.lights,{emissive:{value:new Ze(0)}}]),vertexShader:Ie.meshlambert_vert,fragmentShader:Ie.meshlambert_frag},phong:{uniforms:vt([ne.common,ne.specularmap,ne.envmap,ne.aomap,ne.lightmap,ne.emissivemap,ne.bumpmap,ne.normalmap,ne.displacementmap,ne.fog,ne.lights,{emissive:{value:new Ze(0)},specular:{value:new Ze(1118481)},shininess:{value:30}}]),vertexShader:Ie.meshphong_vert,fragmentShader:Ie.meshphong_frag},standard:{uniforms:vt([ne.common,ne.envmap,ne.aomap,ne.lightmap,ne.emissivemap,ne.bumpmap,ne.normalmap,ne.displacementmap,ne.roughnessmap,ne.metalnessmap,ne.fog,ne.lights,{emissive:{value:new Ze(0)},roughness:{value:1},metalness:{value:0},envMapIntensity:{value:1}}]),vertexShader:Ie.meshphysical_vert,fragmentShader:Ie.meshphysical_frag},toon:{uniforms:vt([ne.common,ne.aomap,ne.lightmap,ne.emissivemap,ne.bumpmap,ne.normalmap,ne.displacementmap,ne.gradientmap,ne.fog,ne.lights,{emissive:{value:new Ze(0)}}]),vertexShader:Ie.meshtoon_vert,fragmentShader:Ie.meshtoon_frag},matcap:{uniforms:vt([ne.common,ne.bumpmap,ne.normalmap,ne.displacementmap,ne.fog,{matcap:{value:null}}]),vertexShader:Ie.meshmatcap_vert,fragmentShader:Ie.meshmatcap_frag},points:{uniforms:vt([ne.points,ne.fog]),vertexShader:Ie.points_vert,fragmentShader:Ie.points_frag},dashed:{uniforms:vt([ne.common,ne.fog,{scale:{value:1},dashSize:{value:1},totalSize:{value:2}}]),vertexShader:Ie.linedashed_vert,fragmentShader:Ie.linedashed_frag},depth:{uniforms:vt([ne.common,ne.displacementmap]),vertexShader:Ie.depth_vert,fragmentShader:Ie.depth_frag},normal:{uniforms:vt([ne.common,ne.bumpmap,ne.normalmap,ne.displacementmap,{opacity:{value:1}}]),vertexShader:Ie.meshnormal_vert,fragmentShader:Ie.meshnormal_frag},sprite:{uniforms:vt([ne.sprite,ne.fog]),vertexShader:Ie.sprite_vert,fragmentShader:Ie.sprite_frag},background:{uniforms:{uvTransform:{value:new Be},t2D:{value:null},backgroundIntensity:{value:1}},vertexShader:Ie.background_vert,fragmentShader:Ie.background_frag},backgroundCube:{uniforms:{envMap:{value:null},flipEnvMap:{value:-1},backgroundBlurriness:{value:0},backgroundIntensity:{value:1},backgroundRotation:{value:new Be}},vertexShader:Ie.backgroundCube_vert,fragmentShader:Ie.backgroundCube_frag},cube:{uniforms:{tCube:{value:null},tFlip:{value:-1},opacity:{value:1}},vertexShader:Ie.cube_vert,fragmentShader:Ie.cube_frag},equirect:{uniforms:{tEquirect:{value:null}},vertexShader:Ie.equirect_vert,fragmentShader:Ie.equirect_frag},distanceRGBA:{uniforms:vt([ne.common,ne.displacementmap,{referencePosition:{value:new Ce},nearDistance:{value:1},farDistance:{value:1e3}}]),vertexShader:Ie.distanceRGBA_vert,fragmentShader:Ie.distanceRGBA_frag},shadow:{uniforms:vt([ne.lights,ne.fog,{color:{value:new Ze(0)},opacity:{value:1}}]),vertexShader:Ie.shadow_vert,fragmentShader:Ie.shadow_frag}};St.physical={uniforms:vt([St.standard.uniforms,{clearcoat:{value:0},clearcoatMap:{value:null},clearcoatMapTransform:{value:new Be},clearcoatNormalMap:{value:null},clearcoatNormalMapTransform:{value:new Be},clearcoatNormalScale:{value:new Ye(1,1)},clearcoatRoughness:{value:0},clearcoatRoughnessMap:{value:null},clearcoatRoughnessMapTransform:{value:new Be},dispersion:{value:0},iridescence:{value:0},iridescenceMap:{value:null},iridescenceMapTransform:{value:new Be},iridescenceIOR:{value:1.3},iridescenceThicknessMinimum:{value:100},iridescenceThicknessMaximum:{value:400},iridescenceThicknessMap:{value:null},iridescenceThicknessMapTransform:{value:new Be},sheen:{value:0},sheenColor:{value:new Ze(0)},sheenColorMap:{value:null},sheenColorMapTransform:{value:new Be},sheenRoughness:{value:1},sheenRoughnessMap:{value:null},sheenRoughnessMapTransform:{value:new Be},transmission:{value:0},transmissionMap:{value:null},transmissionMapTransform:{value:new Be},transmissionSamplerSize:{value:new Ye},transmissionSamplerMap:{value:null},thickness:{value:0},thicknessMap:{value:null},thicknessMapTransform:{value:new Be},attenuationDistance:{value:0},attenuationColor:{value:new Ze(0)},specularColor:{value:new Ze(1,1,1)},specularColorMap:{value:null},specularColorMapTransform:{value:new Be},specularIntensity:{value:1},specularIntensityMap:{value:null},specularIntensityMapTransform:{value:new Be},anisotropyVector:{value:new Ye},anisotropyMap:{value:null},anisotropyMapTransform:{value:new Be}}]),vertexShader:Ie.meshphysical_vert,fragmentShader:Ie.meshphysical_frag};const Sn={r:0,b:0,g:0},Ht=new ia,wc=new tn;function Dc(e,n,t,i,a,o,d){const f=new Ze(0);let b=o===!0?0:1,M,T,v=null,E=0,x=null;function N(_){let m=_.isScene===!0?_.background:null;return m&&m.isTexture&&(m=(_.backgroundBlurriness>0?t:n).get(m)),m}function U(_){let m=!1;const D=N(_);D===null?r(f,b):D&&D.isColor&&(r(D,1),m=!0);const A=e.xr.getEnvironmentBlendMode();A==="additive"?i.buffers.color.setClear(0,0,0,1,d):A==="alpha-blend"&&i.buffers.color.setClear(0,0,0,0,d),(e.autoClear||m)&&(i.buffers.depth.setTest(!0),i.buffers.depth.setMask(!0),i.buffers.color.setMask(!0),e.clear(e.autoClearColor,e.autoClearDepth,e.autoClearStencil))}function s(_,m){const D=N(m);D&&(D.isCubeTexture||D.mapping===Nn)?(T===void 0&&(T=new It(new na(1,1,1),new Ot({name:"BackgroundCubeMaterial",uniforms:rr(St.backgroundCube.uniforms),vertexShader:St.backgroundCube.vertexShader,fragmentShader:St.backgroundCube.fragmentShader,side:At,depthTest:!1,depthWrite:!1,fog:!1,allowOverride:!1})),T.geometry.deleteAttribute("normal"),T.geometry.deleteAttribute("uv"),T.onBeforeRender=function(A,P,H){this.matrixWorld.copyPosition(H.matrixWorld)},Object.defineProperty(T.material,"envMap",{get:function(){return this.uniforms.envMap.value}}),a.update(T)),Ht.copy(m.backgroundRotation),Ht.x*=-1,Ht.y*=-1,Ht.z*=-1,D.isCubeTexture&&D.isRenderTargetTexture===!1&&(Ht.y*=-1,Ht.z*=-1),T.material.uniforms.envMap.value=D,T.material.uniforms.flipEnvMap.value=D.isCubeTexture&&D.isRenderTargetTexture===!1?-1:1,T.material.uniforms.backgroundBlurriness.value=m.backgroundBlurriness,T.material.uniforms.backgroundIntensity.value=m.backgroundIntensity,T.material.uniforms.backgroundRotation.value.setFromMatrix4(wc.makeRotationFromEuler(Ht)),T.material.toneMapped=rt.getTransfer(D.colorSpace)!==qe,(v!==D||E!==D.version||x!==e.toneMapping)&&(T.material.needsUpdate=!0,v=D,E=D.version,x=e.toneMapping),T.layers.enableAll(),_.unshift(T,T.geometry,T.material,0,0,null)):D&&D.isTexture&&(M===void 0&&(M=new It(new Zr(2,2),new Ot({name:"BackgroundMaterial",uniforms:rr(St.background.uniforms),vertexShader:St.background.vertexShader,fragmentShader:St.background.fragmentShader,side:un,depthTest:!1,depthWrite:!1,fog:!1,allowOverride:!1})),M.geometry.deleteAttribute("normal"),Object.defineProperty(M.material,"map",{get:function(){return this.uniforms.t2D.value}}),a.update(M)),M.material.uniforms.t2D.value=D,M.material.uniforms.backgroundIntensity.value=m.backgroundIntensity,M.material.toneMapped=rt.getTransfer(D.colorSpace)!==qe,D.matrixAutoUpdate===!0&&D.updateMatrix(),M.material.uniforms.uvTransform.value.copy(D.matrix),(v!==D||E!==D.version||x!==e.toneMapping)&&(M.material.needsUpdate=!0,v=D,E=D.version,x=e.toneMapping),M.layers.enableAll(),_.unshift(M,M.geometry,M.material,0,0,null))}function r(_,m){_.getRGB(Sn,ta(e)),i.buffers.color.setClear(Sn.r,Sn.g,Sn.b,m,d)}function S(){T!==void 0&&(T.geometry.dispose(),T.material.dispose(),T=void 0),M!==void 0&&(M.geometry.dispose(),M.material.dispose(),M=void 0)}return{getClearColor:function(){return f},setClearColor:function(_,m=1){f.set(_),b=m,r(f,b)},getClearAlpha:function(){return b},setClearAlpha:function(_){b=_,r(f,b)},render:U,addToRenderList:s,dispose:S}}function Lc(e,n){const t=e.getParameter(e.MAX_VERTEX_ATTRIBS),i={},a=E(null);let o=a,d=!1;function f(u,C,F,X,Y){let Z=!1;const W=v(X,F,C);o!==W&&(o=W,M(o.object)),Z=x(u,X,F,Y),Z&&N(u,X,F,Y),Y!==null&&n.update(Y,e.ELEMENT_ARRAY_BUFFER),(Z||d)&&(d=!1,m(u,C,F,X),Y!==null&&e.bindBuffer(e.ELEMENT_ARRAY_BUFFER,n.get(Y).buffer))}function b(){return e.createVertexArray()}function M(u){return e.bindVertexArray(u)}function T(u){return e.deleteVertexArray(u)}function v(u,C,F){const X=F.wireframe===!0;let Y=i[u.id];Y===void 0&&(Y={},i[u.id]=Y);let Z=Y[C.id];Z===void 0&&(Z={},Y[C.id]=Z);let W=Z[X];return W===void 0&&(W=E(b()),Z[X]=W),W}function E(u){const C=[],F=[],X=[];for(let Y=0;Y<t;Y++)C[Y]=0,F[Y]=0,X[Y]=0;return{geometry:null,program:null,wireframe:!1,newAttributes:C,enabledAttributes:F,attributeDivisors:X,object:u,attributes:{},index:null}}function x(u,C,F,X){const Y=o.attributes,Z=C.attributes;let W=0;const ie=F.getAttributes();for(const V in ie)if(ie[V].location>=0){const Te=Y[V];let Ue=Z[V];if(Ue===void 0&&(V==="instanceMatrix"&&u.instanceMatrix&&(Ue=u.instanceMatrix),V==="instanceColor"&&u.instanceColor&&(Ue=u.instanceColor)),Te===void 0||Te.attribute!==Ue||Ue&&Te.data!==Ue.data)return!0;W++}return o.attributesNum!==W||o.index!==X}function N(u,C,F,X){const Y={},Z=C.attributes;let W=0;const ie=F.getAttributes();for(const V in ie)if(ie[V].location>=0){let Te=Z[V];Te===void 0&&(V==="instanceMatrix"&&u.instanceMatrix&&(Te=u.instanceMatrix),V==="instanceColor"&&u.instanceColor&&(Te=u.instanceColor));const Ue={};Ue.attribute=Te,Te&&Te.data&&(Ue.data=Te.data),Y[V]=Ue,W++}o.attributes=Y,o.attributesNum=W,o.index=X}function U(){const u=o.newAttributes;for(let C=0,F=u.length;C<F;C++)u[C]=0}function s(u){r(u,0)}function r(u,C){const F=o.newAttributes,X=o.enabledAttributes,Y=o.attributeDivisors;F[u]=1,X[u]===0&&(e.enableVertexAttribArray(u),X[u]=1),Y[u]!==C&&(e.vertexAttribDivisor(u,C),Y[u]=C)}function S(){const u=o.newAttributes,C=o.enabledAttributes;for(let F=0,X=C.length;F<X;F++)C[F]!==u[F]&&(e.disableVertexAttribArray(F),C[F]=0)}function _(u,C,F,X,Y,Z,W){W===!0?e.vertexAttribIPointer(u,C,F,Y,Z):e.vertexAttribPointer(u,C,F,X,Y,Z)}function m(u,C,F,X){U();const Y=X.attributes,Z=F.getAttributes(),W=C.defaultAttributeValues;for(const ie in Z){const V=Z[ie];if(V.location>=0){let ge=Y[ie];if(ge===void 0&&(ie==="instanceMatrix"&&u.instanceMatrix&&(ge=u.instanceMatrix),ie==="instanceColor"&&u.instanceColor&&(ge=u.instanceColor)),ge!==void 0){const Te=ge.normalized,Ue=ge.itemSize,He=n.get(ge);if(He===void 0)continue;const nt=He.buffer,et=He.type,ke=He.bytesPerElement,z=et===e.INT||et===e.UNSIGNED_INT||ge.gpuType===jr;if(ge.isInterleavedBufferAttribute){const q=ge.data,ce=q.stride,Pe=ge.offset;if(q.isInstancedInterleavedBuffer){for(let Se=0;Se<V.locationSize;Se++)r(V.location+Se,q.meshPerAttribute);u.isInstancedMesh!==!0&&X._maxInstanceCount===void 0&&(X._maxInstanceCount=q.meshPerAttribute*q.count)}else for(let Se=0;Se<V.locationSize;Se++)s(V.location+Se);e.bindBuffer(e.ARRAY_BUFFER,nt);for(let Se=0;Se<V.locationSize;Se++)_(V.location+Se,Ue/V.locationSize,et,Te,ce*ke,(Pe+Ue/V.locationSize*Se)*ke,z)}else{if(ge.isInstancedBufferAttribute){for(let q=0;q<V.locationSize;q++)r(V.location+q,ge.meshPerAttribute);u.isInstancedMesh!==!0&&X._maxInstanceCount===void 0&&(X._maxInstanceCount=ge.meshPerAttribute*ge.count)}else for(let q=0;q<V.locationSize;q++)s(V.location+q);e.bindBuffer(e.ARRAY_BUFFER,nt);for(let q=0;q<V.locationSize;q++)_(V.location+q,Ue/V.locationSize,et,Te,Ue*ke,Ue/V.locationSize*q*ke,z)}}else if(W!==void 0){const Te=W[ie];if(Te!==void 0)switch(Te.length){case 2:e.vertexAttrib2fv(V.location,Te);break;case 3:e.vertexAttrib3fv(V.location,Te);break;case 4:e.vertexAttrib4fv(V.location,Te);break;default:e.vertexAttrib1fv(V.location,Te)}}}}S()}function D(){H();for(const u in i){const C=i[u];for(const F in C){const X=C[F];for(const Y in X)T(X[Y].object),delete X[Y];delete C[F]}delete i[u]}}function A(u){if(i[u.id]===void 0)return;const C=i[u.id];for(const F in C){const X=C[F];for(const Y in X)T(X[Y].object),delete X[Y];delete C[F]}delete i[u.id]}function P(u){for(const C in i){const F=i[C];if(F[u.id]===void 0)continue;const X=F[u.id];for(const Y in X)T(X[Y].object),delete X[Y];delete F[u.id]}}function H(){p(),d=!0,o!==a&&(o=a,M(o.object))}function p(){a.geometry=null,a.program=null,a.wireframe=!1}return{setup:f,reset:H,resetDefaultState:p,dispose:D,releaseStatesOfGeometry:A,releaseStatesOfProgram:P,initAttributes:U,enableAttribute:s,disableUnusedAttributes:S}}function Uc(e,n,t){let i;function a(M){i=M}function o(M,T){e.drawArrays(i,M,T),t.update(T,i,1)}function d(M,T,v){v!==0&&(e.drawArraysInstanced(i,M,T,v),t.update(T,i,v))}function f(M,T,v){if(v===0)return;n.get("WEBGL_multi_draw").multiDrawArraysWEBGL(i,M,0,T,0,v);let x=0;for(let N=0;N<v;N++)x+=T[N];t.update(x,i,1)}function b(M,T,v,E){if(v===0)return;const x=n.get("WEBGL_multi_draw");if(x===null)for(let N=0;N<M.length;N++)d(M[N],T[N],E[N]);else{x.multiDrawArraysInstancedWEBGL(i,M,0,T,0,E,0,v);let N=0;for(let U=0;U<v;U++)N+=T[U]*E[U];t.update(N,i,1)}}this.setMode=a,this.render=o,this.renderInstances=d,this.renderMultiDraw=f,this.renderMultiDrawInstances=b}function yc(e,n,t,i){let a;function o(){if(a!==void 0)return a;if(n.has("EXT_texture_filter_anisotropic")===!0){const P=n.get("EXT_texture_filter_anisotropic");a=e.getParameter(P.MAX_TEXTURE_MAX_ANISOTROPY_EXT)}else a=0;return a}function d(P){return!(P!==yt&&i.convert(P)!==e.getParameter(e.IMPLEMENTATION_COLOR_READ_FORMAT))}function f(P){const H=P===Un&&(n.has("EXT_color_buffer_half_float")||n.has("EXT_color_buffer_float"));return!(P!==Yt&&i.convert(P)!==e.getParameter(e.IMPLEMENTATION_COLOR_READ_TYPE)&&P!==kt&&!H)}function b(P){if(P==="highp"){if(e.getShaderPrecisionFormat(e.VERTEX_SHADER,e.HIGH_FLOAT).precision>0&&e.getShaderPrecisionFormat(e.FRAGMENT_SHADER,e.HIGH_FLOAT).precision>0)return"highp";P="mediump"}return P==="mediump"&&e.getShaderPrecisionFormat(e.VERTEX_SHADER,e.MEDIUM_FLOAT).precision>0&&e.getShaderPrecisionFormat(e.FRAGMENT_SHADER,e.MEDIUM_FLOAT).precision>0?"mediump":"lowp"}let M=t.precision!==void 0?t.precision:"highp";const T=b(M);T!==M&&(console.warn("THREE.WebGLRenderer:",M,"not supported, using",T,"instead."),M=T);const v=t.logarithmicDepthBuffer===!0,E=t.reversedDepthBuffer===!0&&n.has("EXT_clip_control"),x=e.getParameter(e.MAX_TEXTURE_IMAGE_UNITS),N=e.getParameter(e.MAX_VERTEX_TEXTURE_IMAGE_UNITS),U=e.getParameter(e.MAX_TEXTURE_SIZE),s=e.getParameter(e.MAX_CUBE_MAP_TEXTURE_SIZE),r=e.getParameter(e.MAX_VERTEX_ATTRIBS),S=e.getParameter(e.MAX_VERTEX_UNIFORM_VECTORS),_=e.getParameter(e.MAX_VARYING_VECTORS),m=e.getParameter(e.MAX_FRAGMENT_UNIFORM_VECTORS),D=N>0,A=e.getParameter(e.MAX_SAMPLES);return{isWebGL2:!0,getMaxAnisotropy:o,getMaxPrecision:b,textureFormatReadable:d,textureTypeReadable:f,precision:M,logarithmicDepthBuffer:v,reversedDepthBuffer:E,maxTextures:x,maxVertexTextures:N,maxTextureSize:U,maxCubemapSize:s,maxAttributes:r,maxVertexUniforms:S,maxVaryings:_,maxFragmentUniforms:m,vertexTextures:D,maxSamples:A}}function Ic(e){const n=this;let t=null,i=0,a=!1,o=!1;const d=new Wr,f=new Be,b={value:null,needsUpdate:!1};this.uniform=b,this.numPlanes=0,this.numIntersection=0,this.init=function(v,E){const x=v.length!==0||E||i!==0||a;return a=E,i=v.length,x},this.beginShadows=function(){o=!0,T(null)},this.endShadows=function(){o=!1},this.setGlobalState=function(v,E){t=T(v,E,0)},this.setState=function(v,E,x){const N=v.clippingPlanes,U=v.clipIntersection,s=v.clipShadows,r=e.get(v);if(!a||N===null||N.length===0||o&&!s)o?T(null):M();else{const S=o?0:i,_=S*4;let m=r.clippingState||null;b.value=m,m=T(N,E,_,x);for(let D=0;D!==_;++D)m[D]=t[D];r.clippingState=m,this.numIntersection=U?this.numPlanes:0,this.numPlanes+=S}};function M(){b.value!==t&&(b.value=t,b.needsUpdate=i>0),n.numPlanes=i,n.numIntersection=0}function T(v,E,x,N){const U=v!==null?v.length:0;let s=null;if(U!==0){if(s=b.value,N!==!0||s===null){const r=x+U*4,S=E.matrixWorldInverse;f.getNormalMatrix(S),(s===null||s.length<r)&&(s=new Float32Array(r));for(let _=0,m=x;_!==U;++_,m+=4)d.copy(v[_]).applyMatrix4(S,f),d.normal.toArray(s,m),s[m+3]=d.constant}b.value=s,b.needsUpdate=!0}return n.numPlanes=U,n.numIntersection=0,s}}function Nc(e){let n=new WeakMap;function t(d,f){return f===fi?d.mapping=mn:f===di&&(d.mapping=rn),d}function i(d){if(d&&d.isTexture){const f=d.mapping;if(f===fi||f===di)if(n.has(d)){const b=n.get(d).texture;return t(b,d.mapping)}else{const b=d.image;if(b&&b.height>0){const M=new _o(b.height);return M.fromEquirectangularTexture(e,d),n.set(d,M),d.addEventListener("dispose",a),t(M.texture,d.mapping)}else return null}}return d}function a(d){const f=d.target;f.removeEventListener("dispose",a);const b=n.get(f);b!==void 0&&(n.delete(f),b.dispose())}function o(){n=new WeakMap}return{get:i,dispose:o}}const Jt=4,cr=[.125,.215,.35,.446,.526,.582],zt=20,Xn=new So,fr=new Ze;let Yn=null,Kn=0,qn=0,Zn=!1;const Vt=(1+Math.sqrt(5))/2,qt=1/Vt,dr=[new Ce(-Vt,qt,0),new Ce(Vt,qt,0),new Ce(-qt,0,Vt),new Ce(qt,0,Vt),new Ce(0,Vt,-qt),new Ce(0,Vt,qt),new Ce(-1,1,-1),new Ce(1,1,-1),new Ce(-1,1,1),new Ce(1,1,1)],Oc=new Ce;class ur{constructor(n){this._renderer=n,this._pingPongRenderTarget=null,this._lodMax=0,this._cubeSize=0,this._lodPlanes=[],this._sizeLods=[],this._sigmas=[],this._blurMaterial=null,this._cubemapMaterial=null,this._equirectMaterial=null,this._compileMaterial(this._blurMaterial)}fromScene(n,t=0,i=.1,a=100,o={}){const{size:d=256,position:f=Oc}=o;Yn=this._renderer.getRenderTarget(),Kn=this._renderer.getActiveCubeFace(),qn=this._renderer.getActiveMipmapLevel(),Zn=this._renderer.xr.enabled,this._renderer.xr.enabled=!1,this._setSize(d);const b=this._allocateTargets();return b.depthBuffer=!0,this._sceneToCubeUV(n,i,a,b,f),t>0&&this._blur(b,0,0,t),this._applyPMREM(b),this._cleanup(b),b}fromEquirectangular(n,t=null){return this._fromTexture(n,t)}fromCubemap(n,t=null){return this._fromTexture(n,t)}compileCubemapShader(){this._cubemapMaterial===null&&(this._cubemapMaterial=mr(),this._compileMaterial(this._cubemapMaterial))}compileEquirectangularShader(){this._equirectMaterial===null&&(this._equirectMaterial=hr(),this._compileMaterial(this._equirectMaterial))}dispose(){this._dispose(),this._cubemapMaterial!==null&&this._cubemapMaterial.dispose(),this._equirectMaterial!==null&&this._equirectMaterial.dispose()}_setSize(n){this._lodMax=Math.floor(Math.log2(n)),this._cubeSize=Math.pow(2,this._lodMax)}_dispose(){this._blurMaterial!==null&&this._blurMaterial.dispose(),this._pingPongRenderTarget!==null&&this._pingPongRenderTarget.dispose();for(let n=0;n<this._lodPlanes.length;n++)this._lodPlanes[n].dispose()}_cleanup(n){this._renderer.setRenderTarget(Yn,Kn,qn),this._renderer.xr.enabled=Zn,n.scissorTest=!1,En(n,0,0,n.width,n.height)}_fromTexture(n,t){n.mapping===mn||n.mapping===rn?this._setSize(n.image.length===0?16:n.image[0].width||n.image[0].image.width):this._setSize(n.image.width/4),Yn=this._renderer.getRenderTarget(),Kn=this._renderer.getActiveCubeFace(),qn=this._renderer.getActiveMipmapLevel(),Zn=this._renderer.xr.enabled,this._renderer.xr.enabled=!1;const i=t||this._allocateTargets();return this._textureToCubeUV(n,i),this._applyPMREM(i),this._cleanup(i),i}_allocateTargets(){const n=3*Math.max(this._cubeSize,112),t=4*this._cubeSize,i={magFilter:jt,minFilter:jt,generateMipmaps:!1,type:Un,format:yt,colorSpace:yn,depthBuffer:!1},a=pr(n,t,i);if(this._pingPongRenderTarget===null||this._pingPongRenderTarget.width!==n||this._pingPongRenderTarget.height!==t){this._pingPongRenderTarget!==null&&this._dispose(),this._pingPongRenderTarget=pr(n,t,i);const{_lodMax:o}=this;({sizeLods:this._sizeLods,lodPlanes:this._lodPlanes,sigmas:this._sigmas}=Fc(o)),this._blurMaterial=Bc(o,n,t)}return a}_compileMaterial(n){const t=new It(this._lodPlanes[0],n);this._renderer.compile(t,Xn)}_sceneToCubeUV(n,t,i,a,o){const b=new bn(90,1,t,i),M=[1,-1,1,1,1,1],T=[1,1,1,-1,-1,-1],v=this._renderer,E=v.autoClear,x=v.toneMapping;v.getClearColor(fr),v.toneMapping=Nt,v.autoClear=!1,v.state.buffers.depth.getReversed()&&(v.setRenderTarget(a),v.clearDepth(),v.setRenderTarget(null));const U=new Eo({name:"PMREM.Background",side:At,depthWrite:!1,depthTest:!1}),s=new It(new na,U);let r=!1;const S=n.background;S?S.isColor&&(U.color.copy(S),n.background=null,r=!0):(U.color.copy(fr),r=!0);for(let _=0;_<6;_++){const m=_%3;m===0?(b.up.set(0,M[_],0),b.position.set(o.x,o.y,o.z),b.lookAt(o.x+T[_],o.y,o.z)):m===1?(b.up.set(0,0,M[_]),b.position.set(o.x,o.y,o.z),b.lookAt(o.x,o.y+T[_],o.z)):(b.up.set(0,M[_],0),b.position.set(o.x,o.y,o.z),b.lookAt(o.x,o.y,o.z+T[_]));const D=this._cubeSize;En(a,m*D,_>2?D:0,D,D),v.setRenderTarget(a),r&&v.render(s,b),v.render(n,b)}s.geometry.dispose(),s.material.dispose(),v.toneMapping=x,v.autoClear=E,n.background=S}_textureToCubeUV(n,t){const i=this._renderer,a=n.mapping===mn||n.mapping===rn;a?(this._cubemapMaterial===null&&(this._cubemapMaterial=mr()),this._cubemapMaterial.uniforms.flipEnvMap.value=n.isRenderTargetTexture===!1?-1:1):this._equirectMaterial===null&&(this._equirectMaterial=hr());const o=a?this._cubemapMaterial:this._equirectMaterial,d=new It(this._lodPlanes[0],o),f=o.uniforms;f.envMap.value=n;const b=this._cubeSize;En(t,0,0,3*b,2*b),i.setRenderTarget(t),i.render(d,Xn)}_applyPMREM(n){const t=this._renderer,i=t.autoClear;t.autoClear=!1;const a=this._lodPlanes.length;for(let o=1;o<a;o++){const d=Math.sqrt(this._sigmas[o]*this._sigmas[o]-this._sigmas[o-1]*this._sigmas[o-1]),f=dr[(a-o-1)%dr.length];this._blur(n,o-1,o,d,f)}t.autoClear=i}_blur(n,t,i,a,o){const d=this._pingPongRenderTarget;this._halfBlur(n,d,t,i,a,"latitudinal",o),this._halfBlur(d,n,i,i,a,"longitudinal",o)}_halfBlur(n,t,i,a,o,d,f){const b=this._renderer,M=this._blurMaterial;d!=="latitudinal"&&d!=="longitudinal"&&console.error("blur direction must be either latitudinal or longitudinal!");const T=3,v=new It(this._lodPlanes[a],M),E=M.uniforms,x=this._sizeLods[i]-1,N=isFinite(o)?Math.PI/(2*x):2*Math.PI/(2*zt-1),U=o/N,s=isFinite(o)?1+Math.floor(T*U):zt;s>zt&&console.warn(`sigmaRadians, ${o}, is too large and will clip, as it requested ${s} samples when the maximum is set to ${zt}`);const r=[];let S=0;for(let P=0;P<zt;++P){const H=P/U,p=Math.exp(-H*H/2);r.push(p),P===0?S+=p:P<s&&(S+=2*p)}for(let P=0;P<r.length;P++)r[P]=r[P]/S;E.envMap.value=n.texture,E.samples.value=s,E.weights.value=r,E.latitudinal.value=d==="latitudinal",f&&(E.poleAxis.value=f);const{_lodMax:_}=this;E.dTheta.value=N,E.mipInt.value=_-i;const m=this._sizeLods[a],D=3*m*(a>_-Jt?a-_+Jt:0),A=4*(this._cubeSize-m);En(t,D,A,3*m,2*m),b.setRenderTarget(t),b.render(v,Xn)}}function Fc(e){const n=[],t=[],i=[];let a=e;const o=e-Jt+1+cr.length;for(let d=0;d<o;d++){const f=Math.pow(2,a);t.push(f);let b=1/f;d>e-Jt?b=cr[d-e+Jt-1]:d===0&&(b=0),i.push(b);const M=1/(f-2),T=-M,v=1+M,E=[T,T,v,T,v,v,T,T,v,v,T,v],x=6,N=6,U=3,s=2,r=1,S=new Float32Array(U*N*x),_=new Float32Array(s*N*x),m=new Float32Array(r*N*x);for(let A=0;A<x;A++){const P=A%3*2/3-1,H=A>2?0:-1,p=[P,H,0,P+2/3,H,0,P+2/3,H+1,0,P,H,0,P+2/3,H+1,0,P,H+1,0];S.set(p,U*N*A),_.set(E,s*N*A);const u=[A,A,A,A,A,A];m.set(u,r*N*A)}const D=new In;D.setAttribute("position",new dn(S,U)),D.setAttribute("uv",new dn(_,s)),D.setAttribute("faceIndex",new dn(m,r)),n.push(D),a>Jt&&a--}return{lodPlanes:n,sizeLods:t,sigmas:i}}function pr(e,n,t){const i=new nn(e,n,t);return i.texture.mapping=Nn,i.texture.name="PMREM.cubeUv",i.scissorTest=!0,i}function En(e,n,t,i,a){e.viewport.set(n,t,i,a),e.scissor.set(n,t,i,a)}function Bc(e,n,t){const i=new Float32Array(zt),a=new Ce(0,1,0);return new Ot({name:"SphericalGaussianBlur",defines:{n:zt,CUBEUV_TEXEL_WIDTH:1/n,CUBEUV_TEXEL_HEIGHT:1/t,CUBEUV_MAX_MIP:`${e}.0`},uniforms:{envMap:{value:null},samples:{value:1},weights:{value:i},latitudinal:{value:!1},dTheta:{value:0},mipInt:{value:0},poleAxis:{value:a}},vertexShader:gi(),fragmentShader:`

			precision mediump float;
			precision mediump int;

			varying vec3 vOutputDirection;

			uniform sampler2D envMap;
			uniform int samples;
			uniform float weights[ n ];
			uniform bool latitudinal;
			uniform float dTheta;
			uniform float mipInt;
			uniform vec3 poleAxis;

			#define ENVMAP_TYPE_CUBE_UV
			#include <cube_uv_reflection_fragment>

			vec3 getSample( float theta, vec3 axis ) {

				float cosTheta = cos( theta );
				// Rodrigues' axis-angle rotation
				vec3 sampleDirection = vOutputDirection * cosTheta
					+ cross( axis, vOutputDirection ) * sin( theta )
					+ axis * dot( axis, vOutputDirection ) * ( 1.0 - cosTheta );

				return bilinearCubeUV( envMap, sampleDirection, mipInt );

			}

			void main() {

				vec3 axis = latitudinal ? poleAxis : cross( poleAxis, vOutputDirection );

				if ( all( equal( axis, vec3( 0.0 ) ) ) ) {

					axis = vec3( vOutputDirection.z, 0.0, - vOutputDirection.x );

				}

				axis = normalize( axis );

				gl_FragColor = vec4( 0.0, 0.0, 0.0, 1.0 );
				gl_FragColor.rgb += weights[ 0 ] * getSample( 0.0, axis );

				for ( int i = 1; i < n; i++ ) {

					if ( i >= samples ) {

						break;

					}

					float theta = dTheta * float( i );
					gl_FragColor.rgb += weights[ i ] * getSample( -1.0 * theta, axis );
					gl_FragColor.rgb += weights[ i ] * getSample( theta, axis );

				}

			}
		`,blending:Wt,depthTest:!1,depthWrite:!1})}function hr(){return new Ot({name:"EquirectangularToCubeUV",uniforms:{envMap:{value:null}},vertexShader:gi(),fragmentShader:`

			precision mediump float;
			precision mediump int;

			varying vec3 vOutputDirection;

			uniform sampler2D envMap;

			#include <common>

			void main() {

				vec3 outputDirection = normalize( vOutputDirection );
				vec2 uv = equirectUv( outputDirection );

				gl_FragColor = vec4( texture2D ( envMap, uv ).rgb, 1.0 );

			}
		`,blending:Wt,depthTest:!1,depthWrite:!1})}function mr(){return new Ot({name:"CubemapToCubeUV",uniforms:{envMap:{value:null},flipEnvMap:{value:-1}},vertexShader:gi(),fragmentShader:`

			precision mediump float;
			precision mediump int;

			uniform float flipEnvMap;

			varying vec3 vOutputDirection;

			uniform samplerCube envMap;

			void main() {

				gl_FragColor = textureCube( envMap, vec3( flipEnvMap * vOutputDirection.x, vOutputDirection.yz ) );

			}
		`,blending:Wt,depthTest:!1,depthWrite:!1})}function gi(){return`

		precision mediump float;
		precision mediump int;

		attribute float faceIndex;

		varying vec3 vOutputDirection;

		// RH coordinate system; PMREM face-indexing convention
		vec3 getDirection( vec2 uv, float face ) {

			uv = 2.0 * uv - 1.0;

			vec3 direction = vec3( uv, 1.0 );

			if ( face == 0.0 ) {

				direction = direction.zyx; // ( 1, v, u ) pos x

			} else if ( face == 1.0 ) {

				direction = direction.xzy;
				direction.xz *= -1.0; // ( -u, 1, -v ) pos y

			} else if ( face == 2.0 ) {

				direction.x *= -1.0; // ( -u, v, 1 ) pos z

			} else if ( face == 3.0 ) {

				direction = direction.zyx;
				direction.xz *= -1.0; // ( -1, v, -u ) neg x

			} else if ( face == 4.0 ) {

				direction = direction.xzy;
				direction.xy *= -1.0; // ( -u, -1, v ) neg y

			} else if ( face == 5.0 ) {

				direction.z *= -1.0; // ( u, v, -1 ) neg z

			}

			return direction;

		}

		void main() {

			vOutputDirection = getDirection( uv, faceIndex );
			gl_Position = vec4( position, 1.0 );

		}
	`}function Hc(e){let n=new WeakMap,t=null;function i(f){if(f&&f.isTexture){const b=f.mapping,M=b===fi||b===di,T=b===mn||b===rn;if(M||T){let v=n.get(f);const E=v!==void 0?v.texture.pmremVersion:0;if(f.isRenderTargetTexture&&f.pmremVersion!==E)return t===null&&(t=new ur(e)),v=M?t.fromEquirectangular(f,v):t.fromCubemap(f,v),v.texture.pmremVersion=f.pmremVersion,n.set(f,v),v.texture;if(v!==void 0)return v.texture;{const x=f.image;return M&&x&&x.height>0||T&&x&&a(x)?(t===null&&(t=new ur(e)),v=M?t.fromEquirectangular(f):t.fromCubemap(f),v.texture.pmremVersion=f.pmremVersion,n.set(f,v),f.addEventListener("dispose",o),v.texture):null}}}return f}function a(f){let b=0;const M=6;for(let T=0;T<M;T++)f[T]!==void 0&&b++;return b===M}function o(f){const b=f.target;b.removeEventListener("dispose",o);const M=n.get(b);M!==void 0&&(n.delete(b),M.dispose())}function d(){n=new WeakMap,t!==null&&(t.dispose(),t=null)}return{get:i,dispose:d}}function Gc(e){const n={};function t(i){if(n[i]!==void 0)return n[i];let a;switch(i){case"WEBGL_depth_texture":a=e.getExtension("WEBGL_depth_texture")||e.getExtension("MOZ_WEBGL_depth_texture")||e.getExtension("WEBKIT_WEBGL_depth_texture");break;case"EXT_texture_filter_anisotropic":a=e.getExtension("EXT_texture_filter_anisotropic")||e.getExtension("MOZ_EXT_texture_filter_anisotropic")||e.getExtension("WEBKIT_EXT_texture_filter_anisotropic");break;case"WEBGL_compressed_texture_s3tc":a=e.getExtension("WEBGL_compressed_texture_s3tc")||e.getExtension("MOZ_WEBGL_compressed_texture_s3tc")||e.getExtension("WEBKIT_WEBGL_compressed_texture_s3tc");break;case"WEBGL_compressed_texture_pvrtc":a=e.getExtension("WEBGL_compressed_texture_pvrtc")||e.getExtension("WEBKIT_WEBGL_compressed_texture_pvrtc");break;default:a=e.getExtension(i)}return n[i]=a,a}return{has:function(i){return t(i)!==null},init:function(){t("EXT_color_buffer_float"),t("WEBGL_clip_cull_distance"),t("OES_texture_float_linear"),t("EXT_color_buffer_half_float"),t("WEBGL_multisampled_render_to_texture"),t("WEBGL_render_shared_exponent")},get:function(i){const a=t(i);return a===null&&ni("THREE.WebGLRenderer: "+i+" extension not supported."),a}}}function Vc(e,n,t,i){const a={},o=new WeakMap;function d(v){const E=v.target;E.index!==null&&n.remove(E.index);for(const N in E.attributes)n.remove(E.attributes[N]);E.removeEventListener("dispose",d),delete a[E.id];const x=o.get(E);x&&(n.remove(x),o.delete(E)),i.releaseStatesOfGeometry(E),E.isInstancedBufferGeometry===!0&&delete E._maxInstanceCount,t.memory.geometries--}function f(v,E){return a[E.id]===!0||(E.addEventListener("dispose",d),a[E.id]=!0,t.memory.geometries++),E}function b(v){const E=v.attributes;for(const x in E)n.update(E[x],e.ARRAY_BUFFER)}function M(v){const E=[],x=v.index,N=v.attributes.position;let U=0;if(x!==null){const S=x.array;U=x.version;for(let _=0,m=S.length;_<m;_+=3){const D=S[_+0],A=S[_+1],P=S[_+2];E.push(D,A,A,P,P,D)}}else if(N!==void 0){const S=N.array;U=N.version;for(let _=0,m=S.length/3-1;_<m;_+=3){const D=_+0,A=_+1,P=_+2;E.push(D,A,A,P,P,D)}}else return;const s=new(xo(E)?Mo:To)(E,1);s.version=U;const r=o.get(v);r&&n.remove(r),o.set(v,s)}function T(v){const E=o.get(v);if(E){const x=v.index;x!==null&&E.version<x.version&&M(v)}else M(v);return o.get(v)}return{get:f,update:b,getWireframeAttribute:T}}function zc(e,n,t){let i;function a(E){i=E}let o,d;function f(E){o=E.type,d=E.bytesPerElement}function b(E,x){e.drawElements(i,x,o,E*d),t.update(x,i,1)}function M(E,x,N){N!==0&&(e.drawElementsInstanced(i,x,o,E*d,N),t.update(x,i,N))}function T(E,x,N){if(N===0)return;n.get("WEBGL_multi_draw").multiDrawElementsWEBGL(i,x,0,o,E,0,N);let s=0;for(let r=0;r<N;r++)s+=x[r];t.update(s,i,1)}function v(E,x,N,U){if(N===0)return;const s=n.get("WEBGL_multi_draw");if(s===null)for(let r=0;r<E.length;r++)M(E[r]/d,x[r],U[r]);else{s.multiDrawElementsInstancedWEBGL(i,x,0,o,E,0,U,0,N);let r=0;for(let S=0;S<N;S++)r+=x[S]*U[S];t.update(r,i,1)}}this.setMode=a,this.setIndex=f,this.render=b,this.renderInstances=M,this.renderMultiDraw=T,this.renderMultiDrawInstances=v}function kc(e){const n={geometries:0,textures:0},t={frame:0,calls:0,triangles:0,points:0,lines:0};function i(o,d,f){switch(t.calls++,d){case e.TRIANGLES:t.triangles+=f*(o/3);break;case e.LINES:t.lines+=f*(o/2);break;case e.LINE_STRIP:t.lines+=f*(o-1);break;case e.LINE_LOOP:t.lines+=f*o;break;case e.POINTS:t.points+=f*o;break;default:console.error("THREE.WebGLInfo: Unknown draw mode:",d);break}}function a(){t.calls=0,t.triangles=0,t.points=0,t.lines=0}return{memory:n,render:t,programs:null,autoReset:!0,reset:a,update:i}}function Wc(e,n,t){const i=new WeakMap,a=new ot;function o(d,f,b){const M=d.morphTargetInfluences,T=f.morphAttributes.position||f.morphAttributes.normal||f.morphAttributes.color,v=T!==void 0?T.length:0;let E=i.get(f);if(E===void 0||E.count!==v){let p=function(){P.dispose(),i.delete(f),f.removeEventListener("dispose",p)};E!==void 0&&E.texture.dispose();const x=f.morphAttributes.position!==void 0,N=f.morphAttributes.normal!==void 0,U=f.morphAttributes.color!==void 0,s=f.morphAttributes.position||[],r=f.morphAttributes.normal||[],S=f.morphAttributes.color||[];let _=0;x===!0&&(_=1),N===!0&&(_=2),U===!0&&(_=3);let m=f.attributes.position.count*_,D=1;m>n.maxTextureSize&&(D=Math.ceil(m/n.maxTextureSize),m=n.maxTextureSize);const A=new Float32Array(m*D*4*v),P=new ea(A,m,D,v);P.type=kt,P.needsUpdate=!0;const H=_*4;for(let u=0;u<v;u++){const C=s[u],F=r[u],X=S[u],Y=m*D*4*u;for(let Z=0;Z<C.count;Z++){const W=Z*H;x===!0&&(a.fromBufferAttribute(C,Z),A[Y+W+0]=a.x,A[Y+W+1]=a.y,A[Y+W+2]=a.z,A[Y+W+3]=0),N===!0&&(a.fromBufferAttribute(F,Z),A[Y+W+4]=a.x,A[Y+W+5]=a.y,A[Y+W+6]=a.z,A[Y+W+7]=0),U===!0&&(a.fromBufferAttribute(X,Z),A[Y+W+8]=a.x,A[Y+W+9]=a.y,A[Y+W+10]=a.z,A[Y+W+11]=X.itemSize===4?a.w:1)}}E={count:v,texture:P,size:new Ye(m,D)},i.set(f,E),f.addEventListener("dispose",p)}if(d.isInstancedMesh===!0&&d.morphTexture!==null)b.getUniforms().setValue(e,"morphTexture",d.morphTexture,t);else{let x=0;for(let U=0;U<M.length;U++)x+=M[U];const N=f.morphTargetsRelative?1:1-x;b.getUniforms().setValue(e,"morphTargetBaseInfluence",N),b.getUniforms().setValue(e,"morphTargetInfluences",M)}b.getUniforms().setValue(e,"morphTargetsTexture",E.texture,t),b.getUniforms().setValue(e,"morphTargetsTextureSize",E.size)}return{update:o}}function Xc(e,n,t,i){let a=new WeakMap;function o(b){const M=i.render.frame,T=b.geometry,v=n.get(b,T);if(a.get(v)!==M&&(n.update(v),a.set(v,M)),b.isInstancedMesh&&(b.hasEventListener("dispose",f)===!1&&b.addEventListener("dispose",f),a.get(b)!==M&&(t.update(b.instanceMatrix,e.ARRAY_BUFFER),b.instanceColor!==null&&t.update(b.instanceColor,e.ARRAY_BUFFER),a.set(b,M))),b.isSkinnedMesh){const E=b.skeleton;a.get(E)!==M&&(E.update(),a.set(E,M))}return v}function d(){a=new WeakMap}function f(b){const M=b.target;M.removeEventListener("dispose",f),t.remove(M.instanceMatrix),M.instanceColor!==null&&t.remove(M.instanceColor)}return{update:o,dispose:d}}const la=new No,_r=new zr(1,1),ca=new ea,fa=new Io,da=new yo,gr=[],vr=[],Sr=new Float32Array(16),Er=new Float32Array(9),Mr=new Float32Array(4);function an(e,n,t){const i=e[0];if(i<=0||i>0)return e;const a=n*t;let o=gr[a];if(o===void 0&&(o=new Float32Array(a),gr[a]=o),n!==0){i.toArray(o,0);for(let d=1,f=0;d!==n;++d)f+=t,e[d].toArray(o,f)}return o}function st(e,n){if(e.length!==n.length)return!1;for(let t=0,i=e.length;t<i;t++)if(e[t]!==n[t])return!1;return!0}function lt(e,n){for(let t=0,i=n.length;t<i;t++)e[t]=n[t]}function On(e,n){let t=vr[n];t===void 0&&(t=new Int32Array(n),vr[n]=t);for(let i=0;i!==n;++i)t[i]=e.allocateTextureUnit();return t}function Yc(e,n){const t=this.cache;t[0]!==n&&(e.uniform1f(this.addr,n),t[0]=n)}function Kc(e,n){const t=this.cache;if(n.x!==void 0)(t[0]!==n.x||t[1]!==n.y)&&(e.uniform2f(this.addr,n.x,n.y),t[0]=n.x,t[1]=n.y);else{if(st(t,n))return;e.uniform2fv(this.addr,n),lt(t,n)}}function qc(e,n){const t=this.cache;if(n.x!==void 0)(t[0]!==n.x||t[1]!==n.y||t[2]!==n.z)&&(e.uniform3f(this.addr,n.x,n.y,n.z),t[0]=n.x,t[1]=n.y,t[2]=n.z);else if(n.r!==void 0)(t[0]!==n.r||t[1]!==n.g||t[2]!==n.b)&&(e.uniform3f(this.addr,n.r,n.g,n.b),t[0]=n.r,t[1]=n.g,t[2]=n.b);else{if(st(t,n))return;e.uniform3fv(this.addr,n),lt(t,n)}}function Zc(e,n){const t=this.cache;if(n.x!==void 0)(t[0]!==n.x||t[1]!==n.y||t[2]!==n.z||t[3]!==n.w)&&(e.uniform4f(this.addr,n.x,n.y,n.z,n.w),t[0]=n.x,t[1]=n.y,t[2]=n.z,t[3]=n.w);else{if(st(t,n))return;e.uniform4fv(this.addr,n),lt(t,n)}}function jc(e,n){const t=this.cache,i=n.elements;if(i===void 0){if(st(t,n))return;e.uniformMatrix2fv(this.addr,!1,n),lt(t,n)}else{if(st(t,i))return;Mr.set(i),e.uniformMatrix2fv(this.addr,!1,Mr),lt(t,i)}}function $c(e,n){const t=this.cache,i=n.elements;if(i===void 0){if(st(t,n))return;e.uniformMatrix3fv(this.addr,!1,n),lt(t,n)}else{if(st(t,i))return;Er.set(i),e.uniformMatrix3fv(this.addr,!1,Er),lt(t,i)}}function Qc(e,n){const t=this.cache,i=n.elements;if(i===void 0){if(st(t,n))return;e.uniformMatrix4fv(this.addr,!1,n),lt(t,n)}else{if(st(t,i))return;Sr.set(i),e.uniformMatrix4fv(this.addr,!1,Sr),lt(t,i)}}function Jc(e,n){const t=this.cache;t[0]!==n&&(e.uniform1i(this.addr,n),t[0]=n)}function ef(e,n){const t=this.cache;if(n.x!==void 0)(t[0]!==n.x||t[1]!==n.y)&&(e.uniform2i(this.addr,n.x,n.y),t[0]=n.x,t[1]=n.y);else{if(st(t,n))return;e.uniform2iv(this.addr,n),lt(t,n)}}function tf(e,n){const t=this.cache;if(n.x!==void 0)(t[0]!==n.x||t[1]!==n.y||t[2]!==n.z)&&(e.uniform3i(this.addr,n.x,n.y,n.z),t[0]=n.x,t[1]=n.y,t[2]=n.z);else{if(st(t,n))return;e.uniform3iv(this.addr,n),lt(t,n)}}function nf(e,n){const t=this.cache;if(n.x!==void 0)(t[0]!==n.x||t[1]!==n.y||t[2]!==n.z||t[3]!==n.w)&&(e.uniform4i(this.addr,n.x,n.y,n.z,n.w),t[0]=n.x,t[1]=n.y,t[2]=n.z,t[3]=n.w);else{if(st(t,n))return;e.uniform4iv(this.addr,n),lt(t,n)}}function rf(e,n){const t=this.cache;t[0]!==n&&(e.uniform1ui(this.addr,n),t[0]=n)}function af(e,n){const t=this.cache;if(n.x!==void 0)(t[0]!==n.x||t[1]!==n.y)&&(e.uniform2ui(this.addr,n.x,n.y),t[0]=n.x,t[1]=n.y);else{if(st(t,n))return;e.uniform2uiv(this.addr,n),lt(t,n)}}function of(e,n){const t=this.cache;if(n.x!==void 0)(t[0]!==n.x||t[1]!==n.y||t[2]!==n.z)&&(e.uniform3ui(this.addr,n.x,n.y,n.z),t[0]=n.x,t[1]=n.y,t[2]=n.z);else{if(st(t,n))return;e.uniform3uiv(this.addr,n),lt(t,n)}}function sf(e,n){const t=this.cache;if(n.x!==void 0)(t[0]!==n.x||t[1]!==n.y||t[2]!==n.z||t[3]!==n.w)&&(e.uniform4ui(this.addr,n.x,n.y,n.z,n.w),t[0]=n.x,t[1]=n.y,t[2]=n.z,t[3]=n.w);else{if(st(t,n))return;e.uniform4uiv(this.addr,n),lt(t,n)}}function lf(e,n,t){const i=this.cache,a=t.allocateTextureUnit();i[0]!==a&&(e.uniform1i(this.addr,a),i[0]=a);let o;this.type===e.SAMPLER_2D_SHADOW?(_r.compareFunction=kr,o=_r):o=la,t.setTexture2D(n||o,a)}function cf(e,n,t){const i=this.cache,a=t.allocateTextureUnit();i[0]!==a&&(e.uniform1i(this.addr,a),i[0]=a),t.setTexture3D(n||fa,a)}function ff(e,n,t){const i=this.cache,a=t.allocateTextureUnit();i[0]!==a&&(e.uniform1i(this.addr,a),i[0]=a),t.setTextureCube(n||da,a)}function df(e,n,t){const i=this.cache,a=t.allocateTextureUnit();i[0]!==a&&(e.uniform1i(this.addr,a),i[0]=a),t.setTexture2DArray(n||ca,a)}function uf(e){switch(e){case 5126:return Yc;case 35664:return Kc;case 35665:return qc;case 35666:return Zc;case 35674:return jc;case 35675:return $c;case 35676:return Qc;case 5124:case 35670:return Jc;case 35667:case 35671:return ef;case 35668:case 35672:return tf;case 35669:case 35673:return nf;case 5125:return rf;case 36294:return af;case 36295:return of;case 36296:return sf;case 35678:case 36198:case 36298:case 36306:case 35682:return lf;case 35679:case 36299:case 36307:return cf;case 35680:case 36300:case 36308:case 36293:return ff;case 36289:case 36303:case 36311:case 36292:return df}}function pf(e,n){e.uniform1fv(this.addr,n)}function hf(e,n){const t=an(n,this.size,2);e.uniform2fv(this.addr,t)}function mf(e,n){const t=an(n,this.size,3);e.uniform3fv(this.addr,t)}function _f(e,n){const t=an(n,this.size,4);e.uniform4fv(this.addr,t)}function gf(e,n){const t=an(n,this.size,4);e.uniformMatrix2fv(this.addr,!1,t)}function vf(e,n){const t=an(n,this.size,9);e.uniformMatrix3fv(this.addr,!1,t)}function Sf(e,n){const t=an(n,this.size,16);e.uniformMatrix4fv(this.addr,!1,t)}function Ef(e,n){e.uniform1iv(this.addr,n)}function Mf(e,n){e.uniform2iv(this.addr,n)}function Tf(e,n){e.uniform3iv(this.addr,n)}function xf(e,n){e.uniform4iv(this.addr,n)}function Af(e,n){e.uniform1uiv(this.addr,n)}function Rf(e,n){e.uniform2uiv(this.addr,n)}function bf(e,n){e.uniform3uiv(this.addr,n)}function Cf(e,n){e.uniform4uiv(this.addr,n)}function Pf(e,n,t){const i=this.cache,a=n.length,o=On(t,a);st(i,o)||(e.uniform1iv(this.addr,o),lt(i,o));for(let d=0;d!==a;++d)t.setTexture2D(n[d]||la,o[d])}function wf(e,n,t){const i=this.cache,a=n.length,o=On(t,a);st(i,o)||(e.uniform1iv(this.addr,o),lt(i,o));for(let d=0;d!==a;++d)t.setTexture3D(n[d]||fa,o[d])}function Df(e,n,t){const i=this.cache,a=n.length,o=On(t,a);st(i,o)||(e.uniform1iv(this.addr,o),lt(i,o));for(let d=0;d!==a;++d)t.setTextureCube(n[d]||da,o[d])}function Lf(e,n,t){const i=this.cache,a=n.length,o=On(t,a);st(i,o)||(e.uniform1iv(this.addr,o),lt(i,o));for(let d=0;d!==a;++d)t.setTexture2DArray(n[d]||ca,o[d])}function Uf(e){switch(e){case 5126:return pf;case 35664:return hf;case 35665:return mf;case 35666:return _f;case 35674:return gf;case 35675:return vf;case 35676:return Sf;case 5124:case 35670:return Ef;case 35667:case 35671:return Mf;case 35668:case 35672:return Tf;case 35669:case 35673:return xf;case 5125:return Af;case 36294:return Rf;case 36295:return bf;case 36296:return Cf;case 35678:case 36198:case 36298:case 36306:case 35682:return Pf;case 35679:case 36299:case 36307:return wf;case 35680:case 36300:case 36308:case 36293:return Df;case 36289:case 36303:case 36311:case 36292:return Lf}}class yf{constructor(n,t,i){this.id=n,this.addr=i,this.cache=[],this.type=t.type,this.setValue=uf(t.type)}}class If{constructor(n,t,i){this.id=n,this.addr=i,this.cache=[],this.type=t.type,this.size=t.size,this.setValue=Uf(t.type)}}class Nf{constructor(n){this.id=n,this.seq=[],this.map={}}setValue(n,t,i){const a=this.seq;for(let o=0,d=a.length;o!==d;++o){const f=a[o];f.setValue(n,t[f.id],i)}}}const jn=/(\w+)(\])?(\[|\.)?/g;function Tr(e,n){e.seq.push(n),e.map[n.id]=n}function Of(e,n,t){const i=e.name,a=i.length;for(jn.lastIndex=0;;){const o=jn.exec(i),d=jn.lastIndex;let f=o[1];const b=o[2]==="]",M=o[3];if(b&&(f=f|0),M===void 0||M==="["&&d+2===a){Tr(t,M===void 0?new yf(f,e,n):new If(f,e,n));break}else{let v=t.map[f];v===void 0&&(v=new Nf(f),Tr(t,v)),t=v}}}class Pn{constructor(n,t){this.seq=[],this.map={};const i=n.getProgramParameter(t,n.ACTIVE_UNIFORMS);for(let a=0;a<i;++a){const o=n.getActiveUniform(t,a),d=n.getUniformLocation(t,o.name);Of(o,d,this)}}setValue(n,t,i,a){const o=this.map[t];o!==void 0&&o.setValue(n,i,a)}setOptional(n,t,i){const a=t[i];a!==void 0&&this.setValue(n,i,a)}static upload(n,t,i,a){for(let o=0,d=t.length;o!==d;++o){const f=t[o],b=i[f.id];b.needsUpdate!==!1&&f.setValue(n,b.value,a)}}static seqWithValue(n,t){const i=[];for(let a=0,o=n.length;a!==o;++a){const d=n[a];d.id in t&&i.push(d)}return i}}function xr(e,n,t){const i=e.createShader(n);return e.shaderSource(i,t),e.compileShader(i),i}const Ff=37297;let Bf=0;function Hf(e,n){const t=e.split(`
`),i=[],a=Math.max(n-6,0),o=Math.min(n+6,t.length);for(let d=a;d<o;d++){const f=d+1;i.push(`${f===n?">":" "} ${f}: ${t[d]}`)}return i.join(`
`)}const Ar=new Be;function Gf(e){rt._getMatrix(Ar,rt.workingColorSpace,e);const n=`mat3( ${Ar.elements.map(t=>t.toFixed(4))} )`;switch(rt.getTransfer(e)){case ra:return[n,"LinearTransferOETF"];case qe:return[n,"sRGBTransferOETF"];default:return console.warn("THREE.WebGLProgram: Unsupported color space: ",e),[n,"LinearTransferOETF"]}}function Rr(e,n,t){const i=e.getShaderParameter(n,e.COMPILE_STATUS),o=(e.getShaderInfoLog(n)||"").trim();if(i&&o==="")return"";const d=/ERROR: 0:(\d+)/.exec(o);if(d){const f=parseInt(d[1]);return t.toUpperCase()+`

`+o+`

`+Hf(e.getShaderSource(n),f)}else return o}function Vf(e,n){const t=Gf(n);return[`vec4 ${e}( vec4 value ) {`,`	return ${t[1]}( vec4( value.rgb * ${t[0]}, value.a ) );`,"}"].join(`
`)}function zf(e,n){let t;switch(n){case Uo:t="Linear";break;case Lo:t="Reinhard";break;case Do:t="Cineon";break;case wo:t="ACESFilmic";break;case Po:t="AgX";break;case Co:t="Neutral";break;case bo:t="Custom";break;default:console.warn("THREE.WebGLProgram: Unsupported toneMapping:",n),t="Linear"}return"vec3 "+e+"( vec3 color ) { return "+t+"ToneMapping( color ); }"}const Mn=new Ce;function kf(){rt.getLuminanceCoefficients(Mn);const e=Mn.x.toFixed(4),n=Mn.y.toFixed(4),t=Mn.z.toFixed(4);return["float luminance( const in vec3 rgb ) {",`	const vec3 weights = vec3( ${e}, ${n}, ${t} );`,"	return dot( weights, rgb );","}"].join(`
`)}function Wf(e){return[e.extensionClipCullDistance?"#extension GL_ANGLE_clip_cull_distance : require":"",e.extensionMultiDraw?"#extension GL_ANGLE_multi_draw : require":""].filter(cn).join(`
`)}function Xf(e){const n=[];for(const t in e){const i=e[t];i!==!1&&n.push("#define "+t+" "+i)}return n.join(`
`)}function Yf(e,n){const t={},i=e.getProgramParameter(n,e.ACTIVE_ATTRIBUTES);for(let a=0;a<i;a++){const o=e.getActiveAttrib(n,a),d=o.name;let f=1;o.type===e.FLOAT_MAT2&&(f=2),o.type===e.FLOAT_MAT3&&(f=3),o.type===e.FLOAT_MAT4&&(f=4),t[d]={type:o.type,location:e.getAttribLocation(n,d),locationSize:f}}return t}function cn(e){return e!==""}function br(e,n){const t=n.numSpotLightShadows+n.numSpotLightMaps-n.numSpotLightShadowsWithMaps;return e.replace(/NUM_DIR_LIGHTS/g,n.numDirLights).replace(/NUM_SPOT_LIGHTS/g,n.numSpotLights).replace(/NUM_SPOT_LIGHT_MAPS/g,n.numSpotLightMaps).replace(/NUM_SPOT_LIGHT_COORDS/g,t).replace(/NUM_RECT_AREA_LIGHTS/g,n.numRectAreaLights).replace(/NUM_POINT_LIGHTS/g,n.numPointLights).replace(/NUM_HEMI_LIGHTS/g,n.numHemiLights).replace(/NUM_DIR_LIGHT_SHADOWS/g,n.numDirLightShadows).replace(/NUM_SPOT_LIGHT_SHADOWS_WITH_MAPS/g,n.numSpotLightShadowsWithMaps).replace(/NUM_SPOT_LIGHT_SHADOWS/g,n.numSpotLightShadows).replace(/NUM_POINT_LIGHT_SHADOWS/g,n.numPointLightShadows)}function Cr(e,n){return e.replace(/NUM_CLIPPING_PLANES/g,n.numClippingPlanes).replace(/UNION_CLIPPING_PLANES/g,n.numClippingPlanes-n.numClipIntersection)}const Kf=/^[ \t]*#include +<([\w\d./]+)>/gm;function pi(e){return e.replace(Kf,Zf)}const qf=new Map;function Zf(e,n){let t=Ie[n];if(t===void 0){const i=qf.get(n);if(i!==void 0)t=Ie[i],console.warn('THREE.WebGLRenderer: Shader chunk "%s" has been deprecated. Use "%s" instead.',n,i);else throw new Error("Can not resolve #include <"+n+">")}return pi(t)}const jf=/#pragma unroll_loop_start\s+for\s*\(\s*int\s+i\s*=\s*(\d+)\s*;\s*i\s*<\s*(\d+)\s*;\s*i\s*\+\+\s*\)\s*{([\s\S]+?)}\s+#pragma unroll_loop_end/g;function Pr(e){return e.replace(jf,$f)}function $f(e,n,t,i){let a="";for(let o=parseInt(n);o<parseInt(t);o++)a+=i.replace(/\[\s*i\s*\]/g,"[ "+o+" ]").replace(/UNROLLED_LOOP_INDEX/g,o);return a}function wr(e){let n=`precision ${e.precision} float;
	precision ${e.precision} int;
	precision ${e.precision} sampler2D;
	precision ${e.precision} samplerCube;
	precision ${e.precision} sampler3D;
	precision ${e.precision} sampler2DArray;
	precision ${e.precision} sampler2DShadow;
	precision ${e.precision} samplerCubeShadow;
	precision ${e.precision} sampler2DArrayShadow;
	precision ${e.precision} isampler2D;
	precision ${e.precision} isampler3D;
	precision ${e.precision} isamplerCube;
	precision ${e.precision} isampler2DArray;
	precision ${e.precision} usampler2D;
	precision ${e.precision} usampler3D;
	precision ${e.precision} usamplerCube;
	precision ${e.precision} usampler2DArray;
	`;return e.precision==="highp"?n+=`
#define HIGH_PRECISION`:e.precision==="mediump"?n+=`
#define MEDIUM_PRECISION`:e.precision==="lowp"&&(n+=`
#define LOW_PRECISION`),n}function Qf(e){let n="SHADOWMAP_TYPE_BASIC";return e.shadowMapType===Xr?n="SHADOWMAP_TYPE_PCF":e.shadowMapType===Ro?n="SHADOWMAP_TYPE_PCF_SOFT":e.shadowMapType===Dt&&(n="SHADOWMAP_TYPE_VSM"),n}function Jf(e){let n="ENVMAP_TYPE_CUBE";if(e.envMap)switch(e.envMapMode){case mn:case rn:n="ENVMAP_TYPE_CUBE";break;case Nn:n="ENVMAP_TYPE_CUBE_UV";break}return n}function ed(e){let n="ENVMAP_MODE_REFLECTION";return e.envMap&&e.envMapMode===rn&&(n="ENVMAP_MODE_REFRACTION"),n}function td(e){let n="ENVMAP_BLENDING_NONE";if(e.envMap)switch(e.combine){case Ho:n="ENVMAP_BLENDING_MULTIPLY";break;case Bo:n="ENVMAP_BLENDING_MIX";break;case Fo:n="ENVMAP_BLENDING_ADD";break}return n}function nd(e){const n=e.envMapCubeUVHeight;if(n===null)return null;const t=Math.log2(n)-2,i=1/n;return{texelWidth:1/(3*Math.max(Math.pow(2,t),112)),texelHeight:i,maxMip:t}}function id(e,n,t,i){const a=e.getContext(),o=t.defines;let d=t.vertexShader,f=t.fragmentShader;const b=Qf(t),M=Jf(t),T=ed(t),v=td(t),E=nd(t),x=Wf(t),N=Xf(o),U=a.createProgram();let s,r,S=t.glslVersion?"#version "+t.glslVersion+`
`:"";t.isRawShaderMaterial?(s=["#define SHADER_TYPE "+t.shaderType,"#define SHADER_NAME "+t.shaderName,N].filter(cn).join(`
`),s.length>0&&(s+=`
`),r=["#define SHADER_TYPE "+t.shaderType,"#define SHADER_NAME "+t.shaderName,N].filter(cn).join(`
`),r.length>0&&(r+=`
`)):(s=[wr(t),"#define SHADER_TYPE "+t.shaderType,"#define SHADER_NAME "+t.shaderName,N,t.extensionClipCullDistance?"#define USE_CLIP_DISTANCE":"",t.batching?"#define USE_BATCHING":"",t.batchingColor?"#define USE_BATCHING_COLOR":"",t.instancing?"#define USE_INSTANCING":"",t.instancingColor?"#define USE_INSTANCING_COLOR":"",t.instancingMorph?"#define USE_INSTANCING_MORPH":"",t.useFog&&t.fog?"#define USE_FOG":"",t.useFog&&t.fogExp2?"#define FOG_EXP2":"",t.map?"#define USE_MAP":"",t.envMap?"#define USE_ENVMAP":"",t.envMap?"#define "+T:"",t.lightMap?"#define USE_LIGHTMAP":"",t.aoMap?"#define USE_AOMAP":"",t.bumpMap?"#define USE_BUMPMAP":"",t.normalMap?"#define USE_NORMALMAP":"",t.normalMapObjectSpace?"#define USE_NORMALMAP_OBJECTSPACE":"",t.normalMapTangentSpace?"#define USE_NORMALMAP_TANGENTSPACE":"",t.displacementMap?"#define USE_DISPLACEMENTMAP":"",t.emissiveMap?"#define USE_EMISSIVEMAP":"",t.anisotropy?"#define USE_ANISOTROPY":"",t.anisotropyMap?"#define USE_ANISOTROPYMAP":"",t.clearcoatMap?"#define USE_CLEARCOATMAP":"",t.clearcoatRoughnessMap?"#define USE_CLEARCOAT_ROUGHNESSMAP":"",t.clearcoatNormalMap?"#define USE_CLEARCOAT_NORMALMAP":"",t.iridescenceMap?"#define USE_IRIDESCENCEMAP":"",t.iridescenceThicknessMap?"#define USE_IRIDESCENCE_THICKNESSMAP":"",t.specularMap?"#define USE_SPECULARMAP":"",t.specularColorMap?"#define USE_SPECULAR_COLORMAP":"",t.specularIntensityMap?"#define USE_SPECULAR_INTENSITYMAP":"",t.roughnessMap?"#define USE_ROUGHNESSMAP":"",t.metalnessMap?"#define USE_METALNESSMAP":"",t.alphaMap?"#define USE_ALPHAMAP":"",t.alphaHash?"#define USE_ALPHAHASH":"",t.transmission?"#define USE_TRANSMISSION":"",t.transmissionMap?"#define USE_TRANSMISSIONMAP":"",t.thicknessMap?"#define USE_THICKNESSMAP":"",t.sheenColorMap?"#define USE_SHEEN_COLORMAP":"",t.sheenRoughnessMap?"#define USE_SHEEN_ROUGHNESSMAP":"",t.mapUv?"#define MAP_UV "+t.mapUv:"",t.alphaMapUv?"#define ALPHAMAP_UV "+t.alphaMapUv:"",t.lightMapUv?"#define LIGHTMAP_UV "+t.lightMapUv:"",t.aoMapUv?"#define AOMAP_UV "+t.aoMapUv:"",t.emissiveMapUv?"#define EMISSIVEMAP_UV "+t.emissiveMapUv:"",t.bumpMapUv?"#define BUMPMAP_UV "+t.bumpMapUv:"",t.normalMapUv?"#define NORMALMAP_UV "+t.normalMapUv:"",t.displacementMapUv?"#define DISPLACEMENTMAP_UV "+t.displacementMapUv:"",t.metalnessMapUv?"#define METALNESSMAP_UV "+t.metalnessMapUv:"",t.roughnessMapUv?"#define ROUGHNESSMAP_UV "+t.roughnessMapUv:"",t.anisotropyMapUv?"#define ANISOTROPYMAP_UV "+t.anisotropyMapUv:"",t.clearcoatMapUv?"#define CLEARCOATMAP_UV "+t.clearcoatMapUv:"",t.clearcoatNormalMapUv?"#define CLEARCOAT_NORMALMAP_UV "+t.clearcoatNormalMapUv:"",t.clearcoatRoughnessMapUv?"#define CLEARCOAT_ROUGHNESSMAP_UV "+t.clearcoatRoughnessMapUv:"",t.iridescenceMapUv?"#define IRIDESCENCEMAP_UV "+t.iridescenceMapUv:"",t.iridescenceThicknessMapUv?"#define IRIDESCENCE_THICKNESSMAP_UV "+t.iridescenceThicknessMapUv:"",t.sheenColorMapUv?"#define SHEEN_COLORMAP_UV "+t.sheenColorMapUv:"",t.sheenRoughnessMapUv?"#define SHEEN_ROUGHNESSMAP_UV "+t.sheenRoughnessMapUv:"",t.specularMapUv?"#define SPECULARMAP_UV "+t.specularMapUv:"",t.specularColorMapUv?"#define SPECULAR_COLORMAP_UV "+t.specularColorMapUv:"",t.specularIntensityMapUv?"#define SPECULAR_INTENSITYMAP_UV "+t.specularIntensityMapUv:"",t.transmissionMapUv?"#define TRANSMISSIONMAP_UV "+t.transmissionMapUv:"",t.thicknessMapUv?"#define THICKNESSMAP_UV "+t.thicknessMapUv:"",t.vertexTangents&&t.flatShading===!1?"#define USE_TANGENT":"",t.vertexColors?"#define USE_COLOR":"",t.vertexAlphas?"#define USE_COLOR_ALPHA":"",t.vertexUv1s?"#define USE_UV1":"",t.vertexUv2s?"#define USE_UV2":"",t.vertexUv3s?"#define USE_UV3":"",t.pointsUvs?"#define USE_POINTS_UV":"",t.flatShading?"#define FLAT_SHADED":"",t.skinning?"#define USE_SKINNING":"",t.morphTargets?"#define USE_MORPHTARGETS":"",t.morphNormals&&t.flatShading===!1?"#define USE_MORPHNORMALS":"",t.morphColors?"#define USE_MORPHCOLORS":"",t.morphTargetsCount>0?"#define MORPHTARGETS_TEXTURE_STRIDE "+t.morphTextureStride:"",t.morphTargetsCount>0?"#define MORPHTARGETS_COUNT "+t.morphTargetsCount:"",t.doubleSided?"#define DOUBLE_SIDED":"",t.flipSided?"#define FLIP_SIDED":"",t.shadowMapEnabled?"#define USE_SHADOWMAP":"",t.shadowMapEnabled?"#define "+b:"",t.sizeAttenuation?"#define USE_SIZEATTENUATION":"",t.numLightProbes>0?"#define USE_LIGHT_PROBES":"",t.logarithmicDepthBuffer?"#define USE_LOGARITHMIC_DEPTH_BUFFER":"",t.reversedDepthBuffer?"#define USE_REVERSED_DEPTH_BUFFER":"","uniform mat4 modelMatrix;","uniform mat4 modelViewMatrix;","uniform mat4 projectionMatrix;","uniform mat4 viewMatrix;","uniform mat3 normalMatrix;","uniform vec3 cameraPosition;","uniform bool isOrthographic;","#ifdef USE_INSTANCING","	attribute mat4 instanceMatrix;","#endif","#ifdef USE_INSTANCING_COLOR","	attribute vec3 instanceColor;","#endif","#ifdef USE_INSTANCING_MORPH","	uniform sampler2D morphTexture;","#endif","attribute vec3 position;","attribute vec3 normal;","attribute vec2 uv;","#ifdef USE_UV1","	attribute vec2 uv1;","#endif","#ifdef USE_UV2","	attribute vec2 uv2;","#endif","#ifdef USE_UV3","	attribute vec2 uv3;","#endif","#ifdef USE_TANGENT","	attribute vec4 tangent;","#endif","#if defined( USE_COLOR_ALPHA )","	attribute vec4 color;","#elif defined( USE_COLOR )","	attribute vec3 color;","#endif","#ifdef USE_SKINNING","	attribute vec4 skinIndex;","	attribute vec4 skinWeight;","#endif",`
`].filter(cn).join(`
`),r=[wr(t),"#define SHADER_TYPE "+t.shaderType,"#define SHADER_NAME "+t.shaderName,N,t.useFog&&t.fog?"#define USE_FOG":"",t.useFog&&t.fogExp2?"#define FOG_EXP2":"",t.alphaToCoverage?"#define ALPHA_TO_COVERAGE":"",t.map?"#define USE_MAP":"",t.matcap?"#define USE_MATCAP":"",t.envMap?"#define USE_ENVMAP":"",t.envMap?"#define "+M:"",t.envMap?"#define "+T:"",t.envMap?"#define "+v:"",E?"#define CUBEUV_TEXEL_WIDTH "+E.texelWidth:"",E?"#define CUBEUV_TEXEL_HEIGHT "+E.texelHeight:"",E?"#define CUBEUV_MAX_MIP "+E.maxMip+".0":"",t.lightMap?"#define USE_LIGHTMAP":"",t.aoMap?"#define USE_AOMAP":"",t.bumpMap?"#define USE_BUMPMAP":"",t.normalMap?"#define USE_NORMALMAP":"",t.normalMapObjectSpace?"#define USE_NORMALMAP_OBJECTSPACE":"",t.normalMapTangentSpace?"#define USE_NORMALMAP_TANGENTSPACE":"",t.emissiveMap?"#define USE_EMISSIVEMAP":"",t.anisotropy?"#define USE_ANISOTROPY":"",t.anisotropyMap?"#define USE_ANISOTROPYMAP":"",t.clearcoat?"#define USE_CLEARCOAT":"",t.clearcoatMap?"#define USE_CLEARCOATMAP":"",t.clearcoatRoughnessMap?"#define USE_CLEARCOAT_ROUGHNESSMAP":"",t.clearcoatNormalMap?"#define USE_CLEARCOAT_NORMALMAP":"",t.dispersion?"#define USE_DISPERSION":"",t.iridescence?"#define USE_IRIDESCENCE":"",t.iridescenceMap?"#define USE_IRIDESCENCEMAP":"",t.iridescenceThicknessMap?"#define USE_IRIDESCENCE_THICKNESSMAP":"",t.specularMap?"#define USE_SPECULARMAP":"",t.specularColorMap?"#define USE_SPECULAR_COLORMAP":"",t.specularIntensityMap?"#define USE_SPECULAR_INTENSITYMAP":"",t.roughnessMap?"#define USE_ROUGHNESSMAP":"",t.metalnessMap?"#define USE_METALNESSMAP":"",t.alphaMap?"#define USE_ALPHAMAP":"",t.alphaTest?"#define USE_ALPHATEST":"",t.alphaHash?"#define USE_ALPHAHASH":"",t.sheen?"#define USE_SHEEN":"",t.sheenColorMap?"#define USE_SHEEN_COLORMAP":"",t.sheenRoughnessMap?"#define USE_SHEEN_ROUGHNESSMAP":"",t.transmission?"#define USE_TRANSMISSION":"",t.transmissionMap?"#define USE_TRANSMISSIONMAP":"",t.thicknessMap?"#define USE_THICKNESSMAP":"",t.vertexTangents&&t.flatShading===!1?"#define USE_TANGENT":"",t.vertexColors||t.instancingColor||t.batchingColor?"#define USE_COLOR":"",t.vertexAlphas?"#define USE_COLOR_ALPHA":"",t.vertexUv1s?"#define USE_UV1":"",t.vertexUv2s?"#define USE_UV2":"",t.vertexUv3s?"#define USE_UV3":"",t.pointsUvs?"#define USE_POINTS_UV":"",t.gradientMap?"#define USE_GRADIENTMAP":"",t.flatShading?"#define FLAT_SHADED":"",t.doubleSided?"#define DOUBLE_SIDED":"",t.flipSided?"#define FLIP_SIDED":"",t.shadowMapEnabled?"#define USE_SHADOWMAP":"",t.shadowMapEnabled?"#define "+b:"",t.premultipliedAlpha?"#define PREMULTIPLIED_ALPHA":"",t.numLightProbes>0?"#define USE_LIGHT_PROBES":"",t.decodeVideoTexture?"#define DECODE_VIDEO_TEXTURE":"",t.decodeVideoTextureEmissive?"#define DECODE_VIDEO_TEXTURE_EMISSIVE":"",t.logarithmicDepthBuffer?"#define USE_LOGARITHMIC_DEPTH_BUFFER":"",t.reversedDepthBuffer?"#define USE_REVERSED_DEPTH_BUFFER":"","uniform mat4 viewMatrix;","uniform vec3 cameraPosition;","uniform bool isOrthographic;",t.toneMapping!==Nt?"#define TONE_MAPPING":"",t.toneMapping!==Nt?Ie.tonemapping_pars_fragment:"",t.toneMapping!==Nt?zf("toneMapping",t.toneMapping):"",t.dithering?"#define DITHERING":"",t.opaque?"#define OPAQUE":"",Ie.colorspace_pars_fragment,Vf("linearToOutputTexel",t.outputColorSpace),kf(),t.useDepthPacking?"#define DEPTH_PACKING "+t.depthPacking:"",`
`].filter(cn).join(`
`)),d=pi(d),d=br(d,t),d=Cr(d,t),f=pi(f),f=br(f,t),f=Cr(f,t),d=Pr(d),f=Pr(f),t.isRawShaderMaterial!==!0&&(S=`#version 300 es
`,s=[x,"#define attribute in","#define varying out","#define texture2D texture"].join(`
`)+`
`+s,r=["#define varying in",t.glslVersion===or?"":"layout(location = 0) out highp vec4 pc_fragColor;",t.glslVersion===or?"":"#define gl_FragColor pc_fragColor","#define gl_FragDepthEXT gl_FragDepth","#define texture2D texture","#define textureCube texture","#define texture2DProj textureProj","#define texture2DLodEXT textureLod","#define texture2DProjLodEXT textureProjLod","#define textureCubeLodEXT textureLod","#define texture2DGradEXT textureGrad","#define texture2DProjGradEXT textureProjGrad","#define textureCubeGradEXT textureGrad"].join(`
`)+`
`+r);const _=S+s+d,m=S+r+f,D=xr(a,a.VERTEX_SHADER,_),A=xr(a,a.FRAGMENT_SHADER,m);a.attachShader(U,D),a.attachShader(U,A),t.index0AttributeName!==void 0?a.bindAttribLocation(U,0,t.index0AttributeName):t.morphTargets===!0&&a.bindAttribLocation(U,0,"position"),a.linkProgram(U);function P(C){if(e.debug.checkShaderErrors){const F=a.getProgramInfoLog(U)||"",X=a.getShaderInfoLog(D)||"",Y=a.getShaderInfoLog(A)||"",Z=F.trim(),W=X.trim(),ie=Y.trim();let V=!0,ge=!0;if(a.getProgramParameter(U,a.LINK_STATUS)===!1)if(V=!1,typeof e.debug.onShaderError=="function")e.debug.onShaderError(a,U,D,A);else{const Te=Rr(a,D,"vertex"),Ue=Rr(a,A,"fragment");console.error("THREE.WebGLProgram: Shader Error "+a.getError()+" - VALIDATE_STATUS "+a.getProgramParameter(U,a.VALIDATE_STATUS)+`

Material Name: `+C.name+`
Material Type: `+C.type+`

Program Info Log: `+Z+`
`+Te+`
`+Ue)}else Z!==""?console.warn("THREE.WebGLProgram: Program Info Log:",Z):(W===""||ie==="")&&(ge=!1);ge&&(C.diagnostics={runnable:V,programLog:Z,vertexShader:{log:W,prefix:s},fragmentShader:{log:ie,prefix:r}})}a.deleteShader(D),a.deleteShader(A),H=new Pn(a,U),p=Yf(a,U)}let H;this.getUniforms=function(){return H===void 0&&P(this),H};let p;this.getAttributes=function(){return p===void 0&&P(this),p};let u=t.rendererExtensionParallelShaderCompile===!1;return this.isReady=function(){return u===!1&&(u=a.getProgramParameter(U,Ff)),u},this.destroy=function(){i.releaseStatesOfProgram(this),a.deleteProgram(U),this.program=void 0},this.type=t.shaderType,this.name=t.shaderName,this.id=Bf++,this.cacheKey=n,this.usedTimes=1,this.program=U,this.vertexShader=D,this.fragmentShader=A,this}let rd=0;class ad{constructor(){this.shaderCache=new Map,this.materialCache=new Map}update(n){const t=n.vertexShader,i=n.fragmentShader,a=this._getShaderStage(t),o=this._getShaderStage(i),d=this._getShaderCacheForMaterial(n);return d.has(a)===!1&&(d.add(a),a.usedTimes++),d.has(o)===!1&&(d.add(o),o.usedTimes++),this}remove(n){const t=this.materialCache.get(n);for(const i of t)i.usedTimes--,i.usedTimes===0&&this.shaderCache.delete(i.code);return this.materialCache.delete(n),this}getVertexShaderID(n){return this._getShaderStage(n.vertexShader).id}getFragmentShaderID(n){return this._getShaderStage(n.fragmentShader).id}dispose(){this.shaderCache.clear(),this.materialCache.clear()}_getShaderCacheForMaterial(n){const t=this.materialCache;let i=t.get(n);return i===void 0&&(i=new Set,t.set(n,i)),i}_getShaderStage(n){const t=this.shaderCache;let i=t.get(n);return i===void 0&&(i=new od(n),t.set(n,i)),i}}class od{constructor(n){this.id=rd++,this.code=n,this.usedTimes=0}}function sd(e,n,t,i,a,o,d){const f=new Ao,b=new ad,M=new Set,T=[],v=a.logarithmicDepthBuffer,E=a.vertexTextures;let x=a.precision;const N={MeshDepthMaterial:"depth",MeshDistanceMaterial:"distanceRGBA",MeshNormalMaterial:"normal",MeshBasicMaterial:"basic",MeshLambertMaterial:"lambert",MeshPhongMaterial:"phong",MeshToonMaterial:"toon",MeshStandardMaterial:"physical",MeshPhysicalMaterial:"physical",MeshMatcapMaterial:"matcap",LineBasicMaterial:"basic",LineDashedMaterial:"dashed",PointsMaterial:"points",ShadowMaterial:"shadow",SpriteMaterial:"sprite"};function U(p){return M.add(p),p===0?"uv":`uv${p}`}function s(p,u,C,F,X){const Y=F.fog,Z=X.geometry,W=p.isMeshStandardMaterial?F.environment:null,ie=(p.isMeshStandardMaterial?t:n).get(p.envMap||W),V=ie&&ie.mapping===Nn?ie.image.height:null,ge=N[p.type];p.precision!==null&&(x=a.getMaxPrecision(p.precision),x!==p.precision&&console.warn("THREE.WebGLProgram.getParameters:",p.precision,"not supported, using",x,"instead."));const Te=Z.morphAttributes.position||Z.morphAttributes.normal||Z.morphAttributes.color,Ue=Te!==void 0?Te.length:0;let He=0;Z.morphAttributes.position!==void 0&&(He=1),Z.morphAttributes.normal!==void 0&&(He=2),Z.morphAttributes.color!==void 0&&(He=3);let nt,et,ke,z;if(ge){const Ge=St[ge];nt=Ge.vertexShader,et=Ge.fragmentShader}else nt=p.vertexShader,et=p.fragmentShader,b.update(p),ke=b.getVertexShaderID(p),z=b.getFragmentShaderID(p);const q=e.getRenderTarget(),ce=e.state.buffers.depth.getReversed(),Pe=X.isInstancedMesh===!0,Se=X.isBatchedMesh===!0,Oe=!!p.map,pt=!!p.matcap,g=!!ie,je=!!p.aoMap,De=!!p.lightMap,Re=!!p.bumpMap,ue=!!p.normalMap,$e=!!p.displacementMap,pe=!!p.emissiveMap,ye=!!p.metalnessMap,ct=!!p.roughnessMap,it=p.anisotropy>0,h=p.clearcoat>0,l=p.dispersion>0,y=p.iridescence>0,G=p.sheen>0,K=p.transmission>0,B=it&&!!p.anisotropyMap,ve=h&&!!p.clearcoatMap,ee=h&&!!p.clearcoatNormalMap,he=h&&!!p.clearcoatRoughnessMap,me=y&&!!p.iridescenceMap,Q=y&&!!p.iridescenceThicknessMap,oe=G&&!!p.sheenColorMap,Ae=G&&!!p.sheenRoughnessMap,_e=!!p.specularMap,re=!!p.specularColorMap,Le=!!p.specularIntensityMap,R=K&&!!p.transmissionMap,J=K&&!!p.thicknessMap,te=!!p.gradientMap,le=!!p.alphaMap,j=p.alphaTest>0,k=!!p.alphaHash,de=!!p.extensions;let we=Nt;p.toneMapped&&(q===null||q.isXRRenderTarget===!0)&&(we=e.toneMapping);const Xe={shaderID:ge,shaderType:p.type,shaderName:p.name,vertexShader:nt,fragmentShader:et,defines:p.defines,customVertexShaderID:ke,customFragmentShaderID:z,isRawShaderMaterial:p.isRawShaderMaterial===!0,glslVersion:p.glslVersion,precision:x,batching:Se,batchingColor:Se&&X._colorsTexture!==null,instancing:Pe,instancingColor:Pe&&X.instanceColor!==null,instancingMorph:Pe&&X.morphTexture!==null,supportsVertexTextures:E,outputColorSpace:q===null?e.outputColorSpace:q.isXRRenderTarget===!0?q.texture.colorSpace:yn,alphaToCoverage:!!p.alphaToCoverage,map:Oe,matcap:pt,envMap:g,envMapMode:g&&ie.mapping,envMapCubeUVHeight:V,aoMap:je,lightMap:De,bumpMap:Re,normalMap:ue,displacementMap:E&&$e,emissiveMap:pe,normalMapObjectSpace:ue&&p.normalMapType===vo,normalMapTangentSpace:ue&&p.normalMapType===go,metalnessMap:ye,roughnessMap:ct,anisotropy:it,anisotropyMap:B,clearcoat:h,clearcoatMap:ve,clearcoatNormalMap:ee,clearcoatRoughnessMap:he,dispersion:l,iridescence:y,iridescenceMap:me,iridescenceThicknessMap:Q,sheen:G,sheenColorMap:oe,sheenRoughnessMap:Ae,specularMap:_e,specularColorMap:re,specularIntensityMap:Le,transmission:K,transmissionMap:R,thicknessMap:J,gradientMap:te,opaque:p.transparent===!1&&p.blending===Cn&&p.alphaToCoverage===!1,alphaMap:le,alphaTest:j,alphaHash:k,combine:p.combine,mapUv:Oe&&U(p.map.channel),aoMapUv:je&&U(p.aoMap.channel),lightMapUv:De&&U(p.lightMap.channel),bumpMapUv:Re&&U(p.bumpMap.channel),normalMapUv:ue&&U(p.normalMap.channel),displacementMapUv:$e&&U(p.displacementMap.channel),emissiveMapUv:pe&&U(p.emissiveMap.channel),metalnessMapUv:ye&&U(p.metalnessMap.channel),roughnessMapUv:ct&&U(p.roughnessMap.channel),anisotropyMapUv:B&&U(p.anisotropyMap.channel),clearcoatMapUv:ve&&U(p.clearcoatMap.channel),clearcoatNormalMapUv:ee&&U(p.clearcoatNormalMap.channel),clearcoatRoughnessMapUv:he&&U(p.clearcoatRoughnessMap.channel),iridescenceMapUv:me&&U(p.iridescenceMap.channel),iridescenceThicknessMapUv:Q&&U(p.iridescenceThicknessMap.channel),sheenColorMapUv:oe&&U(p.sheenColorMap.channel),sheenRoughnessMapUv:Ae&&U(p.sheenRoughnessMap.channel),specularMapUv:_e&&U(p.specularMap.channel),specularColorMapUv:re&&U(p.specularColorMap.channel),specularIntensityMapUv:Le&&U(p.specularIntensityMap.channel),transmissionMapUv:R&&U(p.transmissionMap.channel),thicknessMapUv:J&&U(p.thicknessMap.channel),alphaMapUv:le&&U(p.alphaMap.channel),vertexTangents:!!Z.attributes.tangent&&(ue||it),vertexColors:p.vertexColors,vertexAlphas:p.vertexColors===!0&&!!Z.attributes.color&&Z.attributes.color.itemSize===4,pointsUvs:X.isPoints===!0&&!!Z.attributes.uv&&(Oe||le),fog:!!Y,useFog:p.fog===!0,fogExp2:!!Y&&Y.isFogExp2,flatShading:p.flatShading===!0&&p.wireframe===!1,sizeAttenuation:p.sizeAttenuation===!0,logarithmicDepthBuffer:v,reversedDepthBuffer:ce,skinning:X.isSkinnedMesh===!0,morphTargets:Z.morphAttributes.position!==void 0,morphNormals:Z.morphAttributes.normal!==void 0,morphColors:Z.morphAttributes.color!==void 0,morphTargetsCount:Ue,morphTextureStride:He,numDirLights:u.directional.length,numPointLights:u.point.length,numSpotLights:u.spot.length,numSpotLightMaps:u.spotLightMap.length,numRectAreaLights:u.rectArea.length,numHemiLights:u.hemi.length,numDirLightShadows:u.directionalShadowMap.length,numPointLightShadows:u.pointShadowMap.length,numSpotLightShadows:u.spotShadowMap.length,numSpotLightShadowsWithMaps:u.numSpotLightShadowsWithMaps,numLightProbes:u.numLightProbes,numClippingPlanes:d.numPlanes,numClipIntersection:d.numIntersection,dithering:p.dithering,shadowMapEnabled:e.shadowMap.enabled&&C.length>0,shadowMapType:e.shadowMap.type,toneMapping:we,decodeVideoTexture:Oe&&p.map.isVideoTexture===!0&&rt.getTransfer(p.map.colorSpace)===qe,decodeVideoTextureEmissive:pe&&p.emissiveMap.isVideoTexture===!0&&rt.getTransfer(p.emissiveMap.colorSpace)===qe,premultipliedAlpha:p.premultipliedAlpha,doubleSided:p.side===Ut,flipSided:p.side===At,useDepthPacking:p.depthPacking>=0,depthPacking:p.depthPacking||0,index0AttributeName:p.index0AttributeName,extensionClipCullDistance:de&&p.extensions.clipCullDistance===!0&&i.has("WEBGL_clip_cull_distance"),extensionMultiDraw:(de&&p.extensions.multiDraw===!0||Se)&&i.has("WEBGL_multi_draw"),rendererExtensionParallelShaderCompile:i.has("KHR_parallel_shader_compile"),customProgramCacheKey:p.customProgramCacheKey()};return Xe.vertexUv1s=M.has(1),Xe.vertexUv2s=M.has(2),Xe.vertexUv3s=M.has(3),M.clear(),Xe}function r(p){const u=[];if(p.shaderID?u.push(p.shaderID):(u.push(p.customVertexShaderID),u.push(p.customFragmentShaderID)),p.defines!==void 0)for(const C in p.defines)u.push(C),u.push(p.defines[C]);return p.isRawShaderMaterial===!1&&(S(u,p),_(u,p),u.push(e.outputColorSpace)),u.push(p.customProgramCacheKey),u.join()}function S(p,u){p.push(u.precision),p.push(u.outputColorSpace),p.push(u.envMapMode),p.push(u.envMapCubeUVHeight),p.push(u.mapUv),p.push(u.alphaMapUv),p.push(u.lightMapUv),p.push(u.aoMapUv),p.push(u.bumpMapUv),p.push(u.normalMapUv),p.push(u.displacementMapUv),p.push(u.emissiveMapUv),p.push(u.metalnessMapUv),p.push(u.roughnessMapUv),p.push(u.anisotropyMapUv),p.push(u.clearcoatMapUv),p.push(u.clearcoatNormalMapUv),p.push(u.clearcoatRoughnessMapUv),p.push(u.iridescenceMapUv),p.push(u.iridescenceThicknessMapUv),p.push(u.sheenColorMapUv),p.push(u.sheenRoughnessMapUv),p.push(u.specularMapUv),p.push(u.specularColorMapUv),p.push(u.specularIntensityMapUv),p.push(u.transmissionMapUv),p.push(u.thicknessMapUv),p.push(u.combine),p.push(u.fogExp2),p.push(u.sizeAttenuation),p.push(u.morphTargetsCount),p.push(u.morphAttributeCount),p.push(u.numDirLights),p.push(u.numPointLights),p.push(u.numSpotLights),p.push(u.numSpotLightMaps),p.push(u.numHemiLights),p.push(u.numRectAreaLights),p.push(u.numDirLightShadows),p.push(u.numPointLightShadows),p.push(u.numSpotLightShadows),p.push(u.numSpotLightShadowsWithMaps),p.push(u.numLightProbes),p.push(u.shadowMapType),p.push(u.toneMapping),p.push(u.numClippingPlanes),p.push(u.numClipIntersection),p.push(u.depthPacking)}function _(p,u){f.disableAll(),u.supportsVertexTextures&&f.enable(0),u.instancing&&f.enable(1),u.instancingColor&&f.enable(2),u.instancingMorph&&f.enable(3),u.matcap&&f.enable(4),u.envMap&&f.enable(5),u.normalMapObjectSpace&&f.enable(6),u.normalMapTangentSpace&&f.enable(7),u.clearcoat&&f.enable(8),u.iridescence&&f.enable(9),u.alphaTest&&f.enable(10),u.vertexColors&&f.enable(11),u.vertexAlphas&&f.enable(12),u.vertexUv1s&&f.enable(13),u.vertexUv2s&&f.enable(14),u.vertexUv3s&&f.enable(15),u.vertexTangents&&f.enable(16),u.anisotropy&&f.enable(17),u.alphaHash&&f.enable(18),u.batching&&f.enable(19),u.dispersion&&f.enable(20),u.batchingColor&&f.enable(21),u.gradientMap&&f.enable(22),p.push(f.mask),f.disableAll(),u.fog&&f.enable(0),u.useFog&&f.enable(1),u.flatShading&&f.enable(2),u.logarithmicDepthBuffer&&f.enable(3),u.reversedDepthBuffer&&f.enable(4),u.skinning&&f.enable(5),u.morphTargets&&f.enable(6),u.morphNormals&&f.enable(7),u.morphColors&&f.enable(8),u.premultipliedAlpha&&f.enable(9),u.shadowMapEnabled&&f.enable(10),u.doubleSided&&f.enable(11),u.flipSided&&f.enable(12),u.useDepthPacking&&f.enable(13),u.dithering&&f.enable(14),u.transmission&&f.enable(15),u.sheen&&f.enable(16),u.opaque&&f.enable(17),u.pointsUvs&&f.enable(18),u.decodeVideoTexture&&f.enable(19),u.decodeVideoTextureEmissive&&f.enable(20),u.alphaToCoverage&&f.enable(21),p.push(f.mask)}function m(p){const u=N[p.type];let C;if(u){const F=St[u];C=mi.clone(F.uniforms)}else C=p.uniforms;return C}function D(p,u){let C;for(let F=0,X=T.length;F<X;F++){const Y=T[F];if(Y.cacheKey===u){C=Y,++C.usedTimes;break}}return C===void 0&&(C=new id(e,u,p,o),T.push(C)),C}function A(p){if(--p.usedTimes===0){const u=T.indexOf(p);T[u]=T[T.length-1],T.pop(),p.destroy()}}function P(p){b.remove(p)}function H(){b.dispose()}return{getParameters:s,getProgramCacheKey:r,getUniforms:m,acquireProgram:D,releaseProgram:A,releaseShaderCache:P,programs:T,dispose:H}}function ld(){let e=new WeakMap;function n(d){return e.has(d)}function t(d){let f=e.get(d);return f===void 0&&(f={},e.set(d,f)),f}function i(d){e.delete(d)}function a(d,f,b){e.get(d)[f]=b}function o(){e=new WeakMap}return{has:n,get:t,remove:i,update:a,dispose:o}}function cd(e,n){return e.groupOrder!==n.groupOrder?e.groupOrder-n.groupOrder:e.renderOrder!==n.renderOrder?e.renderOrder-n.renderOrder:e.material.id!==n.material.id?e.material.id-n.material.id:e.z!==n.z?e.z-n.z:e.id-n.id}function Dr(e,n){return e.groupOrder!==n.groupOrder?e.groupOrder-n.groupOrder:e.renderOrder!==n.renderOrder?e.renderOrder-n.renderOrder:e.z!==n.z?n.z-e.z:e.id-n.id}function Lr(){const e=[];let n=0;const t=[],i=[],a=[];function o(){n=0,t.length=0,i.length=0,a.length=0}function d(v,E,x,N,U,s){let r=e[n];return r===void 0?(r={id:v.id,object:v,geometry:E,material:x,groupOrder:N,renderOrder:v.renderOrder,z:U,group:s},e[n]=r):(r.id=v.id,r.object=v,r.geometry=E,r.material=x,r.groupOrder=N,r.renderOrder=v.renderOrder,r.z=U,r.group=s),n++,r}function f(v,E,x,N,U,s){const r=d(v,E,x,N,U,s);x.transmission>0?i.push(r):x.transparent===!0?a.push(r):t.push(r)}function b(v,E,x,N,U,s){const r=d(v,E,x,N,U,s);x.transmission>0?i.unshift(r):x.transparent===!0?a.unshift(r):t.unshift(r)}function M(v,E){t.length>1&&t.sort(v||cd),i.length>1&&i.sort(E||Dr),a.length>1&&a.sort(E||Dr)}function T(){for(let v=n,E=e.length;v<E;v++){const x=e[v];if(x.id===null)break;x.id=null,x.object=null,x.geometry=null,x.material=null,x.group=null}}return{opaque:t,transmissive:i,transparent:a,init:o,push:f,unshift:b,finish:T,sort:M}}function fd(){let e=new WeakMap;function n(i,a){const o=e.get(i);let d;return o===void 0?(d=new Lr,e.set(i,[d])):a>=o.length?(d=new Lr,o.push(d)):d=o[a],d}function t(){e=new WeakMap}return{get:n,dispose:t}}function dd(){const e={};return{get:function(n){if(e[n.id]!==void 0)return e[n.id];let t;switch(n.type){case"DirectionalLight":t={direction:new Ce,color:new Ze};break;case"SpotLight":t={position:new Ce,direction:new Ce,color:new Ze,distance:0,coneCos:0,penumbraCos:0,decay:0};break;case"PointLight":t={position:new Ce,color:new Ze,distance:0,decay:0};break;case"HemisphereLight":t={direction:new Ce,skyColor:new Ze,groundColor:new Ze};break;case"RectAreaLight":t={color:new Ze,position:new Ce,halfWidth:new Ce,halfHeight:new Ce};break}return e[n.id]=t,t}}}function ud(){const e={};return{get:function(n){if(e[n.id]!==void 0)return e[n.id];let t;switch(n.type){case"DirectionalLight":t={shadowIntensity:1,shadowBias:0,shadowNormalBias:0,shadowRadius:1,shadowMapSize:new Ye};break;case"SpotLight":t={shadowIntensity:1,shadowBias:0,shadowNormalBias:0,shadowRadius:1,shadowMapSize:new Ye};break;case"PointLight":t={shadowIntensity:1,shadowBias:0,shadowNormalBias:0,shadowRadius:1,shadowMapSize:new Ye,shadowCameraNear:1,shadowCameraFar:1e3};break}return e[n.id]=t,t}}}let pd=0;function hd(e,n){return(n.castShadow?2:0)-(e.castShadow?2:0)+(n.map?1:0)-(e.map?1:0)}function md(e){const n=new dd,t=ud(),i={version:0,hash:{directionalLength:-1,pointLength:-1,spotLength:-1,rectAreaLength:-1,hemiLength:-1,numDirectionalShadows:-1,numPointShadows:-1,numSpotShadows:-1,numSpotMaps:-1,numLightProbes:-1},ambient:[0,0,0],probe:[],directional:[],directionalShadow:[],directionalShadowMap:[],directionalShadowMatrix:[],spot:[],spotLightMap:[],spotShadow:[],spotShadowMap:[],spotLightMatrix:[],rectArea:[],rectAreaLTC1:null,rectAreaLTC2:null,point:[],pointShadow:[],pointShadowMap:[],pointShadowMatrix:[],hemi:[],numSpotLightShadowsWithMaps:0,numLightProbes:0};for(let M=0;M<9;M++)i.probe.push(new Ce);const a=new Ce,o=new tn,d=new tn;function f(M){let T=0,v=0,E=0;for(let p=0;p<9;p++)i.probe[p].set(0,0,0);let x=0,N=0,U=0,s=0,r=0,S=0,_=0,m=0,D=0,A=0,P=0;M.sort(hd);for(let p=0,u=M.length;p<u;p++){const C=M[p],F=C.color,X=C.intensity,Y=C.distance,Z=C.shadow&&C.shadow.map?C.shadow.map.texture:null;if(C.isAmbientLight)T+=F.r*X,v+=F.g*X,E+=F.b*X;else if(C.isLightProbe){for(let W=0;W<9;W++)i.probe[W].addScaledVector(C.sh.coefficients[W],X);P++}else if(C.isDirectionalLight){const W=n.get(C);if(W.color.copy(C.color).multiplyScalar(C.intensity),C.castShadow){const ie=C.shadow,V=t.get(C);V.shadowIntensity=ie.intensity,V.shadowBias=ie.bias,V.shadowNormalBias=ie.normalBias,V.shadowRadius=ie.radius,V.shadowMapSize=ie.mapSize,i.directionalShadow[x]=V,i.directionalShadowMap[x]=Z,i.directionalShadowMatrix[x]=C.shadow.matrix,S++}i.directional[x]=W,x++}else if(C.isSpotLight){const W=n.get(C);W.position.setFromMatrixPosition(C.matrixWorld),W.color.copy(F).multiplyScalar(X),W.distance=Y,W.coneCos=Math.cos(C.angle),W.penumbraCos=Math.cos(C.angle*(1-C.penumbra)),W.decay=C.decay,i.spot[U]=W;const ie=C.shadow;if(C.map&&(i.spotLightMap[D]=C.map,D++,ie.updateMatrices(C),C.castShadow&&A++),i.spotLightMatrix[U]=ie.matrix,C.castShadow){const V=t.get(C);V.shadowIntensity=ie.intensity,V.shadowBias=ie.bias,V.shadowNormalBias=ie.normalBias,V.shadowRadius=ie.radius,V.shadowMapSize=ie.mapSize,i.spotShadow[U]=V,i.spotShadowMap[U]=Z,m++}U++}else if(C.isRectAreaLight){const W=n.get(C);W.color.copy(F).multiplyScalar(X),W.halfWidth.set(C.width*.5,0,0),W.halfHeight.set(0,C.height*.5,0),i.rectArea[s]=W,s++}else if(C.isPointLight){const W=n.get(C);if(W.color.copy(C.color).multiplyScalar(C.intensity),W.distance=C.distance,W.decay=C.decay,C.castShadow){const ie=C.shadow,V=t.get(C);V.shadowIntensity=ie.intensity,V.shadowBias=ie.bias,V.shadowNormalBias=ie.normalBias,V.shadowRadius=ie.radius,V.shadowMapSize=ie.mapSize,V.shadowCameraNear=ie.camera.near,V.shadowCameraFar=ie.camera.far,i.pointShadow[N]=V,i.pointShadowMap[N]=Z,i.pointShadowMatrix[N]=C.shadow.matrix,_++}i.point[N]=W,N++}else if(C.isHemisphereLight){const W=n.get(C);W.skyColor.copy(C.color).multiplyScalar(X),W.groundColor.copy(C.groundColor).multiplyScalar(X),i.hemi[r]=W,r++}}s>0&&(e.has("OES_texture_float_linear")===!0?(i.rectAreaLTC1=ne.LTC_FLOAT_1,i.rectAreaLTC2=ne.LTC_FLOAT_2):(i.rectAreaLTC1=ne.LTC_HALF_1,i.rectAreaLTC2=ne.LTC_HALF_2)),i.ambient[0]=T,i.ambient[1]=v,i.ambient[2]=E;const H=i.hash;(H.directionalLength!==x||H.pointLength!==N||H.spotLength!==U||H.rectAreaLength!==s||H.hemiLength!==r||H.numDirectionalShadows!==S||H.numPointShadows!==_||H.numSpotShadows!==m||H.numSpotMaps!==D||H.numLightProbes!==P)&&(i.directional.length=x,i.spot.length=U,i.rectArea.length=s,i.point.length=N,i.hemi.length=r,i.directionalShadow.length=S,i.directionalShadowMap.length=S,i.pointShadow.length=_,i.pointShadowMap.length=_,i.spotShadow.length=m,i.spotShadowMap.length=m,i.directionalShadowMatrix.length=S,i.pointShadowMatrix.length=_,i.spotLightMatrix.length=m+D-A,i.spotLightMap.length=D,i.numSpotLightShadowsWithMaps=A,i.numLightProbes=P,H.directionalLength=x,H.pointLength=N,H.spotLength=U,H.rectAreaLength=s,H.hemiLength=r,H.numDirectionalShadows=S,H.numPointShadows=_,H.numSpotShadows=m,H.numSpotMaps=D,H.numLightProbes=P,i.version=pd++)}function b(M,T){let v=0,E=0,x=0,N=0,U=0;const s=T.matrixWorldInverse;for(let r=0,S=M.length;r<S;r++){const _=M[r];if(_.isDirectionalLight){const m=i.directional[v];m.direction.setFromMatrixPosition(_.matrixWorld),a.setFromMatrixPosition(_.target.matrixWorld),m.direction.sub(a),m.direction.transformDirection(s),v++}else if(_.isSpotLight){const m=i.spot[x];m.position.setFromMatrixPosition(_.matrixWorld),m.position.applyMatrix4(s),m.direction.setFromMatrixPosition(_.matrixWorld),a.setFromMatrixPosition(_.target.matrixWorld),m.direction.sub(a),m.direction.transformDirection(s),x++}else if(_.isRectAreaLight){const m=i.rectArea[N];m.position.setFromMatrixPosition(_.matrixWorld),m.position.applyMatrix4(s),d.identity(),o.copy(_.matrixWorld),o.premultiply(s),d.extractRotation(o),m.halfWidth.set(_.width*.5,0,0),m.halfHeight.set(0,_.height*.5,0),m.halfWidth.applyMatrix4(d),m.halfHeight.applyMatrix4(d),N++}else if(_.isPointLight){const m=i.point[E];m.position.setFromMatrixPosition(_.matrixWorld),m.position.applyMatrix4(s),E++}else if(_.isHemisphereLight){const m=i.hemi[U];m.direction.setFromMatrixPosition(_.matrixWorld),m.direction.transformDirection(s),U++}}}return{setup:f,setupView:b,state:i}}function Ur(e){const n=new md(e),t=[],i=[];function a(T){M.camera=T,t.length=0,i.length=0}function o(T){t.push(T)}function d(T){i.push(T)}function f(){n.setup(t)}function b(T){n.setupView(t,T)}const M={lightsArray:t,shadowsArray:i,camera:null,lights:n,transmissionRenderTarget:{}};return{init:a,state:M,setupLights:f,setupLightsView:b,pushLight:o,pushShadow:d}}function _d(e){let n=new WeakMap;function t(a,o=0){const d=n.get(a);let f;return d===void 0?(f=new Ur(e),n.set(a,[f])):o>=d.length?(f=new Ur(e),d.push(f)):f=d[o],f}function i(){n=new WeakMap}return{get:t,dispose:i}}const gd=`void main() {
	gl_Position = vec4( position, 1.0 );
}`,vd=`uniform sampler2D shadow_pass;
uniform vec2 resolution;
uniform float radius;
#include <packing>
void main() {
	const float samples = float( VSM_SAMPLES );
	float mean = 0.0;
	float squared_mean = 0.0;
	float uvStride = samples <= 1.0 ? 0.0 : 2.0 / ( samples - 1.0 );
	float uvStart = samples <= 1.0 ? 0.0 : - 1.0;
	for ( float i = 0.0; i < samples; i ++ ) {
		float uvOffset = uvStart + i * uvStride;
		#ifdef HORIZONTAL_PASS
			vec2 distribution = unpackRGBATo2Half( texture2D( shadow_pass, ( gl_FragCoord.xy + vec2( uvOffset, 0.0 ) * radius ) / resolution ) );
			mean += distribution.x;
			squared_mean += distribution.y * distribution.y + distribution.x * distribution.x;
		#else
			float depth = unpackRGBAToDepth( texture2D( shadow_pass, ( gl_FragCoord.xy + vec2( 0.0, uvOffset ) * radius ) / resolution ) );
			mean += depth;
			squared_mean += depth * depth;
		#endif
	}
	mean = mean / samples;
	squared_mean = squared_mean / samples;
	float std_dev = sqrt( squared_mean - mean * mean );
	gl_FragColor = pack2HalfToRGBA( vec2( mean, std_dev ) );
}`;function Sd(e,n,t){let i=new Vr;const a=new Ye,o=new Ye,d=new ot,f=new to({depthPacking:no}),b=new io,M={},T=t.maxTextureSize,v={[un]:At,[At]:un,[Ut]:Ut},E=new Ot({defines:{VSM_SAMPLES:8},uniforms:{shadow_pass:{value:null},resolution:{value:new Ye},radius:{value:4}},vertexShader:gd,fragmentShader:vd}),x=E.clone();x.defines.HORIZONTAL_PASS=1;const N=new In;N.setAttribute("position",new dn(new Float32Array([-1,-1,.5,3,-1,.5,-1,3,.5]),3));const U=new It(N,E),s=this;this.enabled=!1,this.autoUpdate=!0,this.needsUpdate=!1,this.type=Xr;let r=this.type;this.render=function(A,P,H){if(s.enabled===!1||s.autoUpdate===!1&&s.needsUpdate===!1||A.length===0)return;const p=e.getRenderTarget(),u=e.getActiveCubeFace(),C=e.getActiveMipmapLevel(),F=e.state;F.setBlending(Wt),F.buffers.depth.getReversed()===!0?F.buffers.color.setClear(0,0,0,0):F.buffers.color.setClear(1,1,1,1),F.buffers.depth.setTest(!0),F.setScissorTest(!1);const X=r!==Dt&&this.type===Dt,Y=r===Dt&&this.type!==Dt;for(let Z=0,W=A.length;Z<W;Z++){const ie=A[Z],V=ie.shadow;if(V===void 0){console.warn("THREE.WebGLShadowMap:",ie,"has no shadow.");continue}if(V.autoUpdate===!1&&V.needsUpdate===!1)continue;a.copy(V.mapSize);const ge=V.getFrameExtents();if(a.multiply(ge),o.copy(V.mapSize),(a.x>T||a.y>T)&&(a.x>T&&(o.x=Math.floor(T/ge.x),a.x=o.x*ge.x,V.mapSize.x=o.x),a.y>T&&(o.y=Math.floor(T/ge.y),a.y=o.y*ge.y,V.mapSize.y=o.y)),V.map===null||X===!0||Y===!0){const Ue=this.type!==Dt?{minFilter:fn,magFilter:fn}:{};V.map!==null&&V.map.dispose(),V.map=new nn(a.x,a.y,Ue),V.map.texture.name=ie.name+".shadowMap",V.camera.updateProjectionMatrix()}e.setRenderTarget(V.map),e.clear();const Te=V.getViewportCount();for(let Ue=0;Ue<Te;Ue++){const He=V.getViewport(Ue);d.set(o.x*He.x,o.y*He.y,o.x*He.z,o.y*He.w),F.viewport(d),V.updateMatrices(ie,Ue),i=V.getFrustum(),m(P,H,V.camera,ie,this.type)}V.isPointLightShadow!==!0&&this.type===Dt&&S(V,H),V.needsUpdate=!1}r=this.type,s.needsUpdate=!1,e.setRenderTarget(p,u,C)};function S(A,P){const H=n.update(U);E.defines.VSM_SAMPLES!==A.blurSamples&&(E.defines.VSM_SAMPLES=A.blurSamples,x.defines.VSM_SAMPLES=A.blurSamples,E.needsUpdate=!0,x.needsUpdate=!0),A.mapPass===null&&(A.mapPass=new nn(a.x,a.y)),E.uniforms.shadow_pass.value=A.map.texture,E.uniforms.resolution.value=A.mapSize,E.uniforms.radius.value=A.radius,e.setRenderTarget(A.mapPass),e.clear(),e.renderBufferDirect(P,null,H,E,U,null),x.uniforms.shadow_pass.value=A.mapPass.texture,x.uniforms.resolution.value=A.mapSize,x.uniforms.radius.value=A.radius,e.setRenderTarget(A.map),e.clear(),e.renderBufferDirect(P,null,H,x,U,null)}function _(A,P,H,p){let u=null;const C=H.isPointLight===!0?A.customDistanceMaterial:A.customDepthMaterial;if(C!==void 0)u=C;else if(u=H.isPointLight===!0?b:f,e.localClippingEnabled&&P.clipShadows===!0&&Array.isArray(P.clippingPlanes)&&P.clippingPlanes.length!==0||P.displacementMap&&P.displacementScale!==0||P.alphaMap&&P.alphaTest>0||P.map&&P.alphaTest>0||P.alphaToCoverage===!0){const F=u.uuid,X=P.uuid;let Y=M[F];Y===void 0&&(Y={},M[F]=Y);let Z=Y[X];Z===void 0&&(Z=u.clone(),Y[X]=Z,P.addEventListener("dispose",D)),u=Z}if(u.visible=P.visible,u.wireframe=P.wireframe,p===Dt?u.side=P.shadowSide!==null?P.shadowSide:P.side:u.side=P.shadowSide!==null?P.shadowSide:v[P.side],u.alphaMap=P.alphaMap,u.alphaTest=P.alphaToCoverage===!0?.5:P.alphaTest,u.map=P.map,u.clipShadows=P.clipShadows,u.clippingPlanes=P.clippingPlanes,u.clipIntersection=P.clipIntersection,u.displacementMap=P.displacementMap,u.displacementScale=P.displacementScale,u.displacementBias=P.displacementBias,u.wireframeLinewidth=P.wireframeLinewidth,u.linewidth=P.linewidth,H.isPointLight===!0&&u.isMeshDistanceMaterial===!0){const F=e.properties.get(u);F.light=H}return u}function m(A,P,H,p,u){if(A.visible===!1)return;if(A.layers.test(P.layers)&&(A.isMesh||A.isLine||A.isPoints)&&(A.castShadow||A.receiveShadow&&u===Dt)&&(!A.frustumCulled||i.intersectsObject(A))){A.modelViewMatrix.multiplyMatrices(H.matrixWorldInverse,A.matrixWorld);const X=n.update(A),Y=A.material;if(Array.isArray(Y)){const Z=X.groups;for(let W=0,ie=Z.length;W<ie;W++){const V=Z[W],ge=Y[V.materialIndex];if(ge&&ge.visible){const Te=_(A,ge,p,u);A.onBeforeShadow(e,A,P,H,X,Te,V),e.renderBufferDirect(H,null,X,Te,A,V),A.onAfterShadow(e,A,P,H,X,Te,V)}}}else if(Y.visible){const Z=_(A,Y,p,u);A.onBeforeShadow(e,A,P,H,X,Z,null),e.renderBufferDirect(H,null,X,Z,A,null),A.onAfterShadow(e,A,P,H,X,Z,null)}}const F=A.children;for(let X=0,Y=F.length;X<Y;X++)m(F[X],P,H,p,u)}function D(A){A.target.removeEventListener("dispose",D);for(const H in M){const p=M[H],u=A.target.uuid;u in p&&(p[u].dispose(),delete p[u])}}}const Ed={[ci]:li,[si]:ri,[oi]:ii,[Dn]:ai,[li]:ci,[ri]:si,[ii]:oi,[ai]:Dn};function Md(e,n){function t(){let R=!1;const J=new ot;let te=null;const le=new ot(0,0,0,0);return{setMask:function(j){te!==j&&!R&&(e.colorMask(j,j,j,j),te=j)},setLocked:function(j){R=j},setClear:function(j,k,de,we,Xe){Xe===!0&&(j*=we,k*=we,de*=we),J.set(j,k,de,we),le.equals(J)===!1&&(e.clearColor(j,k,de,we),le.copy(J))},reset:function(){R=!1,te=null,le.set(-1,0,0,0)}}}function i(){let R=!1,J=!1,te=null,le=null,j=null;return{setReversed:function(k){if(J!==k){const de=n.get("EXT_clip_control");k?de.clipControlEXT(de.LOWER_LEFT_EXT,de.ZERO_TO_ONE_EXT):de.clipControlEXT(de.LOWER_LEFT_EXT,de.NEGATIVE_ONE_TO_ONE_EXT),J=k;const we=j;j=null,this.setClear(we)}},getReversed:function(){return J},setTest:function(k){k?q(e.DEPTH_TEST):ce(e.DEPTH_TEST)},setMask:function(k){te!==k&&!R&&(e.depthMask(k),te=k)},setFunc:function(k){if(J&&(k=Ed[k]),le!==k){switch(k){case ci:e.depthFunc(e.NEVER);break;case li:e.depthFunc(e.ALWAYS);break;case si:e.depthFunc(e.LESS);break;case Dn:e.depthFunc(e.LEQUAL);break;case oi:e.depthFunc(e.EQUAL);break;case ai:e.depthFunc(e.GEQUAL);break;case ri:e.depthFunc(e.GREATER);break;case ii:e.depthFunc(e.NOTEQUAL);break;default:e.depthFunc(e.LEQUAL)}le=k}},setLocked:function(k){R=k},setClear:function(k){j!==k&&(J&&(k=1-k),e.clearDepth(k),j=k)},reset:function(){R=!1,te=null,le=null,j=null,J=!1}}}function a(){let R=!1,J=null,te=null,le=null,j=null,k=null,de=null,we=null,Xe=null;return{setTest:function(Ge){R||(Ge?q(e.STENCIL_TEST):ce(e.STENCIL_TEST))},setMask:function(Ge){J!==Ge&&!R&&(e.stencilMask(Ge),J=Ge)},setFunc:function(Ge,wt,Rt){(te!==Ge||le!==wt||j!==Rt)&&(e.stencilFunc(Ge,wt,Rt),te=Ge,le=wt,j=Rt)},setOp:function(Ge,wt,Rt){(k!==Ge||de!==wt||we!==Rt)&&(e.stencilOp(Ge,wt,Rt),k=Ge,de=wt,we=Rt)},setLocked:function(Ge){R=Ge},setClear:function(Ge){Xe!==Ge&&(e.clearStencil(Ge),Xe=Ge)},reset:function(){R=!1,J=null,te=null,le=null,j=null,k=null,de=null,we=null,Xe=null}}}const o=new t,d=new i,f=new a,b=new WeakMap,M=new WeakMap;let T={},v={},E=new WeakMap,x=[],N=null,U=!1,s=null,r=null,S=null,_=null,m=null,D=null,A=null,P=new Ze(0,0,0),H=0,p=!1,u=null,C=null,F=null,X=null,Y=null;const Z=e.getParameter(e.MAX_COMBINED_TEXTURE_IMAGE_UNITS);let W=!1,ie=0;const V=e.getParameter(e.VERSION);V.indexOf("WebGL")!==-1?(ie=parseFloat(/^WebGL (\d)/.exec(V)[1]),W=ie>=1):V.indexOf("OpenGL ES")!==-1&&(ie=parseFloat(/^OpenGL ES (\d)/.exec(V)[1]),W=ie>=2);let ge=null,Te={};const Ue=e.getParameter(e.SCISSOR_BOX),He=e.getParameter(e.VIEWPORT),nt=new ot().fromArray(Ue),et=new ot().fromArray(He);function ke(R,J,te,le){const j=new Uint8Array(4),k=e.createTexture();e.bindTexture(R,k),e.texParameteri(R,e.TEXTURE_MIN_FILTER,e.NEAREST),e.texParameteri(R,e.TEXTURE_MAG_FILTER,e.NEAREST);for(let de=0;de<te;de++)R===e.TEXTURE_3D||R===e.TEXTURE_2D_ARRAY?e.texImage3D(J,0,e.RGBA,1,1,le,0,e.RGBA,e.UNSIGNED_BYTE,j):e.texImage2D(J+de,0,e.RGBA,1,1,0,e.RGBA,e.UNSIGNED_BYTE,j);return k}const z={};z[e.TEXTURE_2D]=ke(e.TEXTURE_2D,e.TEXTURE_2D,1),z[e.TEXTURE_CUBE_MAP]=ke(e.TEXTURE_CUBE_MAP,e.TEXTURE_CUBE_MAP_POSITIVE_X,6),z[e.TEXTURE_2D_ARRAY]=ke(e.TEXTURE_2D_ARRAY,e.TEXTURE_2D_ARRAY,1,1),z[e.TEXTURE_3D]=ke(e.TEXTURE_3D,e.TEXTURE_3D,1,1),o.setClear(0,0,0,1),d.setClear(1),f.setClear(0),q(e.DEPTH_TEST),d.setFunc(Dn),Re(!1),ue(er),q(e.CULL_FACE),je(Wt);function q(R){T[R]!==!0&&(e.enable(R),T[R]=!0)}function ce(R){T[R]!==!1&&(e.disable(R),T[R]=!1)}function Pe(R,J){return v[R]!==J?(e.bindFramebuffer(R,J),v[R]=J,R===e.DRAW_FRAMEBUFFER&&(v[e.FRAMEBUFFER]=J),R===e.FRAMEBUFFER&&(v[e.DRAW_FRAMEBUFFER]=J),!0):!1}function Se(R,J){let te=x,le=!1;if(R){te=E.get(J),te===void 0&&(te=[],E.set(J,te));const j=R.textures;if(te.length!==j.length||te[0]!==e.COLOR_ATTACHMENT0){for(let k=0,de=j.length;k<de;k++)te[k]=e.COLOR_ATTACHMENT0+k;te.length=j.length,le=!0}}else te[0]!==e.BACK&&(te[0]=e.BACK,le=!0);le&&e.drawBuffers(te)}function Oe(R){return N!==R?(e.useProgram(R),N=R,!0):!1}const pt={[sn]:e.FUNC_ADD,[Pa]:e.FUNC_SUBTRACT,[Ca]:e.FUNC_REVERSE_SUBTRACT};pt[Go]=e.MIN,pt[Vo]=e.MAX;const g={[ka]:e.ZERO,[za]:e.ONE,[Va]:e.SRC_COLOR,[Ga]:e.SRC_ALPHA,[Ha]:e.SRC_ALPHA_SATURATE,[Ba]:e.DST_COLOR,[Fa]:e.DST_ALPHA,[Oa]:e.ONE_MINUS_SRC_COLOR,[Na]:e.ONE_MINUS_SRC_ALPHA,[Ia]:e.ONE_MINUS_DST_COLOR,[ya]:e.ONE_MINUS_DST_ALPHA,[Ua]:e.CONSTANT_COLOR,[La]:e.ONE_MINUS_CONSTANT_COLOR,[Da]:e.CONSTANT_ALPHA,[wa]:e.ONE_MINUS_CONSTANT_ALPHA};function je(R,J,te,le,j,k,de,we,Xe,Ge){if(R===Wt){U===!0&&(ce(e.BLEND),U=!1);return}if(U===!1&&(q(e.BLEND),U=!0),R!==mo){if(R!==s||Ge!==p){if((r!==sn||m!==sn)&&(e.blendEquation(e.FUNC_ADD),r=sn,m=sn),Ge)switch(R){case Cn:e.blendFuncSeparate(e.ONE,e.ONE_MINUS_SRC_ALPHA,e.ONE,e.ONE_MINUS_SRC_ALPHA);break;case ir:e.blendFunc(e.ONE,e.ONE);break;case nr:e.blendFuncSeparate(e.ZERO,e.ONE_MINUS_SRC_COLOR,e.ZERO,e.ONE);break;case tr:e.blendFuncSeparate(e.DST_COLOR,e.ONE_MINUS_SRC_ALPHA,e.ZERO,e.ONE);break;default:console.error("THREE.WebGLState: Invalid blending: ",R);break}else switch(R){case Cn:e.blendFuncSeparate(e.SRC_ALPHA,e.ONE_MINUS_SRC_ALPHA,e.ONE,e.ONE_MINUS_SRC_ALPHA);break;case ir:e.blendFuncSeparate(e.SRC_ALPHA,e.ONE,e.ONE,e.ONE);break;case nr:console.error("THREE.WebGLState: SubtractiveBlending requires material.premultipliedAlpha = true");break;case tr:console.error("THREE.WebGLState: MultiplyBlending requires material.premultipliedAlpha = true");break;default:console.error("THREE.WebGLState: Invalid blending: ",R);break}S=null,_=null,D=null,A=null,P.set(0,0,0),H=0,s=R,p=Ge}return}j=j||J,k=k||te,de=de||le,(J!==r||j!==m)&&(e.blendEquationSeparate(pt[J],pt[j]),r=J,m=j),(te!==S||le!==_||k!==D||de!==A)&&(e.blendFuncSeparate(g[te],g[le],g[k],g[de]),S=te,_=le,D=k,A=de),(we.equals(P)===!1||Xe!==H)&&(e.blendColor(we.r,we.g,we.b,Xe),P.copy(we),H=Xe),s=R,p=!1}function De(R,J){R.side===Ut?ce(e.CULL_FACE):q(e.CULL_FACE);let te=R.side===At;J&&(te=!te),Re(te),R.blending===Cn&&R.transparent===!1?je(Wt):je(R.blending,R.blendEquation,R.blendSrc,R.blendDst,R.blendEquationAlpha,R.blendSrcAlpha,R.blendDstAlpha,R.blendColor,R.blendAlpha,R.premultipliedAlpha),d.setFunc(R.depthFunc),d.setTest(R.depthTest),d.setMask(R.depthWrite),o.setMask(R.colorWrite);const le=R.stencilWrite;f.setTest(le),le&&(f.setMask(R.stencilWriteMask),f.setFunc(R.stencilFunc,R.stencilRef,R.stencilFuncMask),f.setOp(R.stencilFail,R.stencilZFail,R.stencilZPass)),pe(R.polygonOffset,R.polygonOffsetFactor,R.polygonOffsetUnits),R.alphaToCoverage===!0?q(e.SAMPLE_ALPHA_TO_COVERAGE):ce(e.SAMPLE_ALPHA_TO_COVERAGE)}function Re(R){u!==R&&(R?e.frontFace(e.CW):e.frontFace(e.CCW),u=R)}function ue(R){R!==po?(q(e.CULL_FACE),R!==C&&(R===er?e.cullFace(e.BACK):R===ho?e.cullFace(e.FRONT):e.cullFace(e.FRONT_AND_BACK))):ce(e.CULL_FACE),C=R}function $e(R){R!==F&&(W&&e.lineWidth(R),F=R)}function pe(R,J,te){R?(q(e.POLYGON_OFFSET_FILL),(X!==J||Y!==te)&&(e.polygonOffset(J,te),X=J,Y=te)):ce(e.POLYGON_OFFSET_FILL)}function ye(R){R?q(e.SCISSOR_TEST):ce(e.SCISSOR_TEST)}function ct(R){R===void 0&&(R=e.TEXTURE0+Z-1),ge!==R&&(e.activeTexture(R),ge=R)}function it(R,J,te){te===void 0&&(ge===null?te=e.TEXTURE0+Z-1:te=ge);let le=Te[te];le===void 0&&(le={type:void 0,texture:void 0},Te[te]=le),(le.type!==R||le.texture!==J)&&(ge!==te&&(e.activeTexture(te),ge=te),e.bindTexture(R,J||z[R]),le.type=R,le.texture=J)}function h(){const R=Te[ge];R!==void 0&&R.type!==void 0&&(e.bindTexture(R.type,null),R.type=void 0,R.texture=void 0)}function l(){try{e.compressedTexImage2D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function y(){try{e.compressedTexImage3D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function G(){try{e.texSubImage2D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function K(){try{e.texSubImage3D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function B(){try{e.compressedTexSubImage2D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function ve(){try{e.compressedTexSubImage3D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function ee(){try{e.texStorage2D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function he(){try{e.texStorage3D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function me(){try{e.texImage2D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function Q(){try{e.texImage3D(...arguments)}catch(R){console.error("THREE.WebGLState:",R)}}function oe(R){nt.equals(R)===!1&&(e.scissor(R.x,R.y,R.z,R.w),nt.copy(R))}function Ae(R){et.equals(R)===!1&&(e.viewport(R.x,R.y,R.z,R.w),et.copy(R))}function _e(R,J){let te=M.get(J);te===void 0&&(te=new WeakMap,M.set(J,te));let le=te.get(R);le===void 0&&(le=e.getUniformBlockIndex(J,R.name),te.set(R,le))}function re(R,J){const le=M.get(J).get(R);b.get(J)!==le&&(e.uniformBlockBinding(J,le,R.__bindingPointIndex),b.set(J,le))}function Le(){e.disable(e.BLEND),e.disable(e.CULL_FACE),e.disable(e.DEPTH_TEST),e.disable(e.POLYGON_OFFSET_FILL),e.disable(e.SCISSOR_TEST),e.disable(e.STENCIL_TEST),e.disable(e.SAMPLE_ALPHA_TO_COVERAGE),e.blendEquation(e.FUNC_ADD),e.blendFunc(e.ONE,e.ZERO),e.blendFuncSeparate(e.ONE,e.ZERO,e.ONE,e.ZERO),e.blendColor(0,0,0,0),e.colorMask(!0,!0,!0,!0),e.clearColor(0,0,0,0),e.depthMask(!0),e.depthFunc(e.LESS),d.setReversed(!1),e.clearDepth(1),e.stencilMask(4294967295),e.stencilFunc(e.ALWAYS,0,4294967295),e.stencilOp(e.KEEP,e.KEEP,e.KEEP),e.clearStencil(0),e.cullFace(e.BACK),e.frontFace(e.CCW),e.polygonOffset(0,0),e.activeTexture(e.TEXTURE0),e.bindFramebuffer(e.FRAMEBUFFER,null),e.bindFramebuffer(e.DRAW_FRAMEBUFFER,null),e.bindFramebuffer(e.READ_FRAMEBUFFER,null),e.useProgram(null),e.lineWidth(1),e.scissor(0,0,e.canvas.width,e.canvas.height),e.viewport(0,0,e.canvas.width,e.canvas.height),T={},ge=null,Te={},v={},E=new WeakMap,x=[],N=null,U=!1,s=null,r=null,S=null,_=null,m=null,D=null,A=null,P=new Ze(0,0,0),H=0,p=!1,u=null,C=null,F=null,X=null,Y=null,nt.set(0,0,e.canvas.width,e.canvas.height),et.set(0,0,e.canvas.width,e.canvas.height),o.reset(),d.reset(),f.reset()}return{buffers:{color:o,depth:d,stencil:f},enable:q,disable:ce,bindFramebuffer:Pe,drawBuffers:Se,useProgram:Oe,setBlending:je,setMaterial:De,setFlipSided:Re,setCullFace:ue,setLineWidth:$e,setPolygonOffset:pe,setScissorTest:ye,activeTexture:ct,bindTexture:it,unbindTexture:h,compressedTexImage2D:l,compressedTexImage3D:y,texImage2D:me,texImage3D:Q,updateUBOMapping:_e,uniformBlockBinding:re,texStorage2D:ee,texStorage3D:he,texSubImage2D:G,texSubImage3D:K,compressedTexSubImage2D:B,compressedTexSubImage3D:ve,scissor:oe,viewport:Ae,reset:Le}}function Td(e,n,t,i,a,o,d){const f=n.has("WEBGL_multisampled_render_to_texture")?n.get("WEBGL_multisampled_render_to_texture"):null,b=typeof navigator>"u"?!1:/OculusBrowser/g.test(navigator.userAgent),M=new Ye,T=new WeakMap;let v;const E=new WeakMap;let x=!1;try{x=typeof OffscreenCanvas<"u"&&new OffscreenCanvas(1,1).getContext("2d")!==null}catch{}function N(h,l){return x?new OffscreenCanvas(h,l):Oo("canvas")}function U(h,l,y){let G=1;const K=it(h);if((K.width>y||K.height>y)&&(G=y/Math.max(K.width,K.height)),G<1)if(typeof HTMLImageElement<"u"&&h instanceof HTMLImageElement||typeof HTMLCanvasElement<"u"&&h instanceof HTMLCanvasElement||typeof ImageBitmap<"u"&&h instanceof ImageBitmap||typeof VideoFrame<"u"&&h instanceof VideoFrame){const B=Math.floor(G*K.width),ve=Math.floor(G*K.height);v===void 0&&(v=N(B,ve));const ee=l?N(B,ve):v;return ee.width=B,ee.height=ve,ee.getContext("2d").drawImage(h,0,0,B,ve),console.warn("THREE.WebGLRenderer: Texture has been resized from ("+K.width+"x"+K.height+") to ("+B+"x"+ve+")."),ee}else return"data"in h&&console.warn("THREE.WebGLRenderer: Image in DataTexture is too big ("+K.width+"x"+K.height+")."),h;return h}function s(h){return h.generateMipmaps}function r(h){e.generateMipmap(h)}function S(h){return h.isWebGLCubeRenderTarget?e.TEXTURE_CUBE_MAP:h.isWebGL3DRenderTarget?e.TEXTURE_3D:h.isWebGLArrayRenderTarget||h.isCompressedArrayTexture?e.TEXTURE_2D_ARRAY:e.TEXTURE_2D}function _(h,l,y,G,K=!1){if(h!==null){if(e[h]!==void 0)return e[h];console.warn("THREE.WebGLRenderer: Attempt to use non-existing WebGL internal format '"+h+"'")}let B=l;if(l===e.RED&&(y===e.FLOAT&&(B=e.R32F),y===e.HALF_FLOAT&&(B=e.R16F),y===e.UNSIGNED_BYTE&&(B=e.R8)),l===e.RED_INTEGER&&(y===e.UNSIGNED_BYTE&&(B=e.R8UI),y===e.UNSIGNED_SHORT&&(B=e.R16UI),y===e.UNSIGNED_INT&&(B=e.R32UI),y===e.BYTE&&(B=e.R8I),y===e.SHORT&&(B=e.R16I),y===e.INT&&(B=e.R32I)),l===e.RG&&(y===e.FLOAT&&(B=e.RG32F),y===e.HALF_FLOAT&&(B=e.RG16F),y===e.UNSIGNED_BYTE&&(B=e.RG8)),l===e.RG_INTEGER&&(y===e.UNSIGNED_BYTE&&(B=e.RG8UI),y===e.UNSIGNED_SHORT&&(B=e.RG16UI),y===e.UNSIGNED_INT&&(B=e.RG32UI),y===e.BYTE&&(B=e.RG8I),y===e.SHORT&&(B=e.RG16I),y===e.INT&&(B=e.RG32I)),l===e.RGB_INTEGER&&(y===e.UNSIGNED_BYTE&&(B=e.RGB8UI),y===e.UNSIGNED_SHORT&&(B=e.RGB16UI),y===e.UNSIGNED_INT&&(B=e.RGB32UI),y===e.BYTE&&(B=e.RGB8I),y===e.SHORT&&(B=e.RGB16I),y===e.INT&&(B=e.RGB32I)),l===e.RGBA_INTEGER&&(y===e.UNSIGNED_BYTE&&(B=e.RGBA8UI),y===e.UNSIGNED_SHORT&&(B=e.RGBA16UI),y===e.UNSIGNED_INT&&(B=e.RGBA32UI),y===e.BYTE&&(B=e.RGBA8I),y===e.SHORT&&(B=e.RGBA16I),y===e.INT&&(B=e.RGBA32I)),l===e.RGB&&(y===e.UNSIGNED_INT_5_9_9_9_REV&&(B=e.RGB9_E5),y===e.UNSIGNED_INT_10F_11F_11F_REV&&(B=e.R11F_G11F_B10F)),l===e.RGBA){const ve=K?ra:rt.getTransfer(G);y===e.FLOAT&&(B=e.RGBA32F),y===e.HALF_FLOAT&&(B=e.RGBA16F),y===e.UNSIGNED_BYTE&&(B=ve===qe?e.SRGB8_ALPHA8:e.RGBA8),y===e.UNSIGNED_SHORT_4_4_4_4&&(B=e.RGBA4),y===e.UNSIGNED_SHORT_5_5_5_1&&(B=e.RGB5_A1)}return(B===e.R16F||B===e.R32F||B===e.RG16F||B===e.RG32F||B===e.RGBA16F||B===e.RGBA32F)&&n.get("EXT_color_buffer_float"),B}function m(h,l){let y;return h?l===null||l===hn||l===pn?y=e.DEPTH24_STENCIL8:l===kt?y=e.DEPTH32F_STENCIL8:l===Ln&&(y=e.DEPTH24_STENCIL8,console.warn("DepthTexture: 16 bit depth attachment is not supported with stencil. Using 24-bit attachment.")):l===null||l===hn||l===pn?y=e.DEPTH_COMPONENT24:l===kt?y=e.DEPTH_COMPONENT32F:l===Ln&&(y=e.DEPTH_COMPONENT16),y}function D(h,l){return s(h)===!0||h.isFramebufferTexture&&h.minFilter!==fn&&h.minFilter!==jt?Math.log2(Math.max(l.width,l.height))+1:h.mipmaps!==void 0&&h.mipmaps.length>0?h.mipmaps.length:h.isCompressedTexture&&Array.isArray(h.image)?l.mipmaps.length:1}function A(h){const l=h.target;l.removeEventListener("dispose",A),H(l),l.isVideoTexture&&T.delete(l)}function P(h){const l=h.target;l.removeEventListener("dispose",P),u(l)}function H(h){const l=i.get(h);if(l.__webglInit===void 0)return;const y=h.source,G=E.get(y);if(G){const K=G[l.__cacheKey];K.usedTimes--,K.usedTimes===0&&p(h),Object.keys(G).length===0&&E.delete(y)}i.remove(h)}function p(h){const l=i.get(h);e.deleteTexture(l.__webglTexture);const y=h.source,G=E.get(y);delete G[l.__cacheKey],d.memory.textures--}function u(h){const l=i.get(h);if(h.depthTexture&&(h.depthTexture.dispose(),i.remove(h.depthTexture)),h.isWebGLCubeRenderTarget)for(let G=0;G<6;G++){if(Array.isArray(l.__webglFramebuffer[G]))for(let K=0;K<l.__webglFramebuffer[G].length;K++)e.deleteFramebuffer(l.__webglFramebuffer[G][K]);else e.deleteFramebuffer(l.__webglFramebuffer[G]);l.__webglDepthbuffer&&e.deleteRenderbuffer(l.__webglDepthbuffer[G])}else{if(Array.isArray(l.__webglFramebuffer))for(let G=0;G<l.__webglFramebuffer.length;G++)e.deleteFramebuffer(l.__webglFramebuffer[G]);else e.deleteFramebuffer(l.__webglFramebuffer);if(l.__webglDepthbuffer&&e.deleteRenderbuffer(l.__webglDepthbuffer),l.__webglMultisampledFramebuffer&&e.deleteFramebuffer(l.__webglMultisampledFramebuffer),l.__webglColorRenderbuffer)for(let G=0;G<l.__webglColorRenderbuffer.length;G++)l.__webglColorRenderbuffer[G]&&e.deleteRenderbuffer(l.__webglColorRenderbuffer[G]);l.__webglDepthRenderbuffer&&e.deleteRenderbuffer(l.__webglDepthRenderbuffer)}const y=h.textures;for(let G=0,K=y.length;G<K;G++){const B=i.get(y[G]);B.__webglTexture&&(e.deleteTexture(B.__webglTexture),d.memory.textures--),i.remove(y[G])}i.remove(h)}let C=0;function F(){C=0}function X(){const h=C;return h>=a.maxTextures&&console.warn("THREE.WebGLTextures: Trying to use "+h+" texture units while this GPU supports only "+a.maxTextures),C+=1,h}function Y(h){const l=[];return l.push(h.wrapS),l.push(h.wrapT),l.push(h.wrapR||0),l.push(h.magFilter),l.push(h.minFilter),l.push(h.anisotropy),l.push(h.internalFormat),l.push(h.format),l.push(h.type),l.push(h.generateMipmaps),l.push(h.premultiplyAlpha),l.push(h.flipY),l.push(h.unpackAlignment),l.push(h.colorSpace),l.join()}function Z(h,l){const y=i.get(h);if(h.isVideoTexture&&ye(h),h.isRenderTargetTexture===!1&&h.isExternalTexture!==!0&&h.version>0&&y.__version!==h.version){const G=h.image;if(G===null)console.warn("THREE.WebGLRenderer: Texture marked for update but no image data found.");else if(G.complete===!1)console.warn("THREE.WebGLRenderer: Texture marked for update but image is incomplete");else{z(y,h,l);return}}else h.isExternalTexture&&(y.__webglTexture=h.sourceTexture?h.sourceTexture:null);t.bindTexture(e.TEXTURE_2D,y.__webglTexture,e.TEXTURE0+l)}function W(h,l){const y=i.get(h);if(h.isRenderTargetTexture===!1&&h.version>0&&y.__version!==h.version){z(y,h,l);return}t.bindTexture(e.TEXTURE_2D_ARRAY,y.__webglTexture,e.TEXTURE0+l)}function ie(h,l){const y=i.get(h);if(h.isRenderTargetTexture===!1&&h.version>0&&y.__version!==h.version){z(y,h,l);return}t.bindTexture(e.TEXTURE_3D,y.__webglTexture,e.TEXTURE0+l)}function V(h,l){const y=i.get(h);if(h.version>0&&y.__version!==h.version){q(y,h,l);return}t.bindTexture(e.TEXTURE_CUBE_MAP,y.__webglTexture,e.TEXTURE0+l)}const ge={[Ya]:e.REPEAT,[Xa]:e.CLAMP_TO_EDGE,[Wa]:e.MIRRORED_REPEAT},Te={[fn]:e.NEAREST,[Ka]:e.NEAREST_MIPMAP_NEAREST,[vn]:e.NEAREST_MIPMAP_LINEAR,[jt]:e.LINEAR,[Gn]:e.LINEAR_MIPMAP_NEAREST,[ln]:e.LINEAR_MIPMAP_LINEAR},Ue={[eo]:e.NEVER,[Ja]:e.ALWAYS,[Qa]:e.LESS,[kr]:e.LEQUAL,[$a]:e.EQUAL,[ja]:e.GEQUAL,[Za]:e.GREATER,[qa]:e.NOTEQUAL};function He(h,l){if(l.type===kt&&n.has("OES_texture_float_linear")===!1&&(l.magFilter===jt||l.magFilter===Gn||l.magFilter===vn||l.magFilter===ln||l.minFilter===jt||l.minFilter===Gn||l.minFilter===vn||l.minFilter===ln)&&console.warn("THREE.WebGLRenderer: Unable to use linear filtering with floating point textures. OES_texture_float_linear not supported on this device."),e.texParameteri(h,e.TEXTURE_WRAP_S,ge[l.wrapS]),e.texParameteri(h,e.TEXTURE_WRAP_T,ge[l.wrapT]),(h===e.TEXTURE_3D||h===e.TEXTURE_2D_ARRAY)&&e.texParameteri(h,e.TEXTURE_WRAP_R,ge[l.wrapR]),e.texParameteri(h,e.TEXTURE_MAG_FILTER,Te[l.magFilter]),e.texParameteri(h,e.TEXTURE_MIN_FILTER,Te[l.minFilter]),l.compareFunction&&(e.texParameteri(h,e.TEXTURE_COMPARE_MODE,e.COMPARE_REF_TO_TEXTURE),e.texParameteri(h,e.TEXTURE_COMPARE_FUNC,Ue[l.compareFunction])),n.has("EXT_texture_filter_anisotropic")===!0){if(l.magFilter===fn||l.minFilter!==vn&&l.minFilter!==ln||l.type===kt&&n.has("OES_texture_float_linear")===!1)return;if(l.anisotropy>1||i.get(l).__currentAnisotropy){const y=n.get("EXT_texture_filter_anisotropic");e.texParameterf(h,y.TEXTURE_MAX_ANISOTROPY_EXT,Math.min(l.anisotropy,a.getMaxAnisotropy())),i.get(l).__currentAnisotropy=l.anisotropy}}}function nt(h,l){let y=!1;h.__webglInit===void 0&&(h.__webglInit=!0,l.addEventListener("dispose",A));const G=l.source;let K=E.get(G);K===void 0&&(K={},E.set(G,K));const B=Y(l);if(B!==h.__cacheKey){K[B]===void 0&&(K[B]={texture:e.createTexture(),usedTimes:0},d.memory.textures++,y=!0),K[B].usedTimes++;const ve=K[h.__cacheKey];ve!==void 0&&(K[h.__cacheKey].usedTimes--,ve.usedTimes===0&&p(l)),h.__cacheKey=B,h.__webglTexture=K[B].texture}return y}function et(h,l,y){return Math.floor(Math.floor(h/y)/l)}function ke(h,l,y,G){const B=h.updateRanges;if(B.length===0)t.texSubImage2D(e.TEXTURE_2D,0,0,0,l.width,l.height,y,G,l.data);else{B.sort((Q,oe)=>Q.start-oe.start);let ve=0;for(let Q=1;Q<B.length;Q++){const oe=B[ve],Ae=B[Q],_e=oe.start+oe.count,re=et(Ae.start,l.width,4),Le=et(oe.start,l.width,4);Ae.start<=_e+1&&re===Le&&et(Ae.start+Ae.count-1,l.width,4)===re?oe.count=Math.max(oe.count,Ae.start+Ae.count-oe.start):(++ve,B[ve]=Ae)}B.length=ve+1;const ee=e.getParameter(e.UNPACK_ROW_LENGTH),he=e.getParameter(e.UNPACK_SKIP_PIXELS),me=e.getParameter(e.UNPACK_SKIP_ROWS);e.pixelStorei(e.UNPACK_ROW_LENGTH,l.width);for(let Q=0,oe=B.length;Q<oe;Q++){const Ae=B[Q],_e=Math.floor(Ae.start/4),re=Math.ceil(Ae.count/4),Le=_e%l.width,R=Math.floor(_e/l.width),J=re,te=1;e.pixelStorei(e.UNPACK_SKIP_PIXELS,Le),e.pixelStorei(e.UNPACK_SKIP_ROWS,R),t.texSubImage2D(e.TEXTURE_2D,0,Le,R,J,te,y,G,l.data)}h.clearUpdateRanges(),e.pixelStorei(e.UNPACK_ROW_LENGTH,ee),e.pixelStorei(e.UNPACK_SKIP_PIXELS,he),e.pixelStorei(e.UNPACK_SKIP_ROWS,me)}}function z(h,l,y){let G=e.TEXTURE_2D;(l.isDataArrayTexture||l.isCompressedArrayTexture)&&(G=e.TEXTURE_2D_ARRAY),l.isData3DTexture&&(G=e.TEXTURE_3D);const K=nt(h,l),B=l.source;t.bindTexture(G,h.__webglTexture,e.TEXTURE0+y);const ve=i.get(B);if(B.version!==ve.__version||K===!0){t.activeTexture(e.TEXTURE0+y);const ee=rt.getPrimaries(rt.workingColorSpace),he=l.colorSpace===Zt?null:rt.getPrimaries(l.colorSpace),me=l.colorSpace===Zt||ee===he?e.NONE:e.BROWSER_DEFAULT_WEBGL;e.pixelStorei(e.UNPACK_FLIP_Y_WEBGL,l.flipY),e.pixelStorei(e.UNPACK_PREMULTIPLY_ALPHA_WEBGL,l.premultiplyAlpha),e.pixelStorei(e.UNPACK_ALIGNMENT,l.unpackAlignment),e.pixelStorei(e.UNPACK_COLORSPACE_CONVERSION_WEBGL,me);let Q=U(l.image,!1,a.maxTextureSize);Q=ct(l,Q);const oe=o.convert(l.format,l.colorSpace),Ae=o.convert(l.type);let _e=_(l.internalFormat,oe,Ae,l.colorSpace,l.isVideoTexture);He(G,l);let re;const Le=l.mipmaps,R=l.isVideoTexture!==!0,J=ve.__version===void 0||K===!0,te=B.dataReady,le=D(l,Q);if(l.isDepthTexture)_e=m(l.format===wn,l.type),J&&(R?t.texStorage2D(e.TEXTURE_2D,1,_e,Q.width,Q.height):t.texImage2D(e.TEXTURE_2D,0,_e,Q.width,Q.height,0,oe,Ae,null));else if(l.isDataTexture)if(Le.length>0){R&&J&&t.texStorage2D(e.TEXTURE_2D,le,_e,Le[0].width,Le[0].height);for(let j=0,k=Le.length;j<k;j++)re=Le[j],R?te&&t.texSubImage2D(e.TEXTURE_2D,j,0,0,re.width,re.height,oe,Ae,re.data):t.texImage2D(e.TEXTURE_2D,j,_e,re.width,re.height,0,oe,Ae,re.data);l.generateMipmaps=!1}else R?(J&&t.texStorage2D(e.TEXTURE_2D,le,_e,Q.width,Q.height),te&&ke(l,Q,oe,Ae)):t.texImage2D(e.TEXTURE_2D,0,_e,Q.width,Q.height,0,oe,Ae,Q.data);else if(l.isCompressedTexture)if(l.isCompressedArrayTexture){R&&J&&t.texStorage3D(e.TEXTURE_2D_ARRAY,le,_e,Le[0].width,Le[0].height,Q.depth);for(let j=0,k=Le.length;j<k;j++)if(re=Le[j],l.format!==yt)if(oe!==null)if(R){if(te)if(l.layerUpdates.size>0){const de=ar(re.width,re.height,l.format,l.type);for(const we of l.layerUpdates){const Xe=re.data.subarray(we*de/re.data.BYTES_PER_ELEMENT,(we+1)*de/re.data.BYTES_PER_ELEMENT);t.compressedTexSubImage3D(e.TEXTURE_2D_ARRAY,j,0,0,we,re.width,re.height,1,oe,Xe)}l.clearLayerUpdates()}else t.compressedTexSubImage3D(e.TEXTURE_2D_ARRAY,j,0,0,0,re.width,re.height,Q.depth,oe,re.data)}else t.compressedTexImage3D(e.TEXTURE_2D_ARRAY,j,_e,re.width,re.height,Q.depth,0,re.data,0,0);else console.warn("THREE.WebGLRenderer: Attempt to load unsupported compressed texture format in .uploadTexture()");else R?te&&t.texSubImage3D(e.TEXTURE_2D_ARRAY,j,0,0,0,re.width,re.height,Q.depth,oe,Ae,re.data):t.texImage3D(e.TEXTURE_2D_ARRAY,j,_e,re.width,re.height,Q.depth,0,oe,Ae,re.data)}else{R&&J&&t.texStorage2D(e.TEXTURE_2D,le,_e,Le[0].width,Le[0].height);for(let j=0,k=Le.length;j<k;j++)re=Le[j],l.format!==yt?oe!==null?R?te&&t.compressedTexSubImage2D(e.TEXTURE_2D,j,0,0,re.width,re.height,oe,re.data):t.compressedTexImage2D(e.TEXTURE_2D,j,_e,re.width,re.height,0,re.data):console.warn("THREE.WebGLRenderer: Attempt to load unsupported compressed texture format in .uploadTexture()"):R?te&&t.texSubImage2D(e.TEXTURE_2D,j,0,0,re.width,re.height,oe,Ae,re.data):t.texImage2D(e.TEXTURE_2D,j,_e,re.width,re.height,0,oe,Ae,re.data)}else if(l.isDataArrayTexture)if(R){if(J&&t.texStorage3D(e.TEXTURE_2D_ARRAY,le,_e,Q.width,Q.height,Q.depth),te)if(l.layerUpdates.size>0){const j=ar(Q.width,Q.height,l.format,l.type);for(const k of l.layerUpdates){const de=Q.data.subarray(k*j/Q.data.BYTES_PER_ELEMENT,(k+1)*j/Q.data.BYTES_PER_ELEMENT);t.texSubImage3D(e.TEXTURE_2D_ARRAY,0,0,0,k,Q.width,Q.height,1,oe,Ae,de)}l.clearLayerUpdates()}else t.texSubImage3D(e.TEXTURE_2D_ARRAY,0,0,0,0,Q.width,Q.height,Q.depth,oe,Ae,Q.data)}else t.texImage3D(e.TEXTURE_2D_ARRAY,0,_e,Q.width,Q.height,Q.depth,0,oe,Ae,Q.data);else if(l.isData3DTexture)R?(J&&t.texStorage3D(e.TEXTURE_3D,le,_e,Q.width,Q.height,Q.depth),te&&t.texSubImage3D(e.TEXTURE_3D,0,0,0,0,Q.width,Q.height,Q.depth,oe,Ae,Q.data)):t.texImage3D(e.TEXTURE_3D,0,_e,Q.width,Q.height,Q.depth,0,oe,Ae,Q.data);else if(l.isFramebufferTexture){if(J)if(R)t.texStorage2D(e.TEXTURE_2D,le,_e,Q.width,Q.height);else{let j=Q.width,k=Q.height;for(let de=0;de<le;de++)t.texImage2D(e.TEXTURE_2D,de,_e,j,k,0,oe,Ae,null),j>>=1,k>>=1}}else if(Le.length>0){if(R&&J){const j=it(Le[0]);t.texStorage2D(e.TEXTURE_2D,le,_e,j.width,j.height)}for(let j=0,k=Le.length;j<k;j++)re=Le[j],R?te&&t.texSubImage2D(e.TEXTURE_2D,j,0,0,oe,Ae,re):t.texImage2D(e.TEXTURE_2D,j,_e,oe,Ae,re);l.generateMipmaps=!1}else if(R){if(J){const j=it(Q);t.texStorage2D(e.TEXTURE_2D,le,_e,j.width,j.height)}te&&t.texSubImage2D(e.TEXTURE_2D,0,0,0,oe,Ae,Q)}else t.texImage2D(e.TEXTURE_2D,0,_e,oe,Ae,Q);s(l)&&r(G),ve.__version=B.version,l.onUpdate&&l.onUpdate(l)}h.__version=l.version}function q(h,l,y){if(l.image.length!==6)return;const G=nt(h,l),K=l.source;t.bindTexture(e.TEXTURE_CUBE_MAP,h.__webglTexture,e.TEXTURE0+y);const B=i.get(K);if(K.version!==B.__version||G===!0){t.activeTexture(e.TEXTURE0+y);const ve=rt.getPrimaries(rt.workingColorSpace),ee=l.colorSpace===Zt?null:rt.getPrimaries(l.colorSpace),he=l.colorSpace===Zt||ve===ee?e.NONE:e.BROWSER_DEFAULT_WEBGL;e.pixelStorei(e.UNPACK_FLIP_Y_WEBGL,l.flipY),e.pixelStorei(e.UNPACK_PREMULTIPLY_ALPHA_WEBGL,l.premultiplyAlpha),e.pixelStorei(e.UNPACK_ALIGNMENT,l.unpackAlignment),e.pixelStorei(e.UNPACK_COLORSPACE_CONVERSION_WEBGL,he);const me=l.isCompressedTexture||l.image[0].isCompressedTexture,Q=l.image[0]&&l.image[0].isDataTexture,oe=[];for(let k=0;k<6;k++)!me&&!Q?oe[k]=U(l.image[k],!0,a.maxCubemapSize):oe[k]=Q?l.image[k].image:l.image[k],oe[k]=ct(l,oe[k]);const Ae=oe[0],_e=o.convert(l.format,l.colorSpace),re=o.convert(l.type),Le=_(l.internalFormat,_e,re,l.colorSpace),R=l.isVideoTexture!==!0,J=B.__version===void 0||G===!0,te=K.dataReady;let le=D(l,Ae);He(e.TEXTURE_CUBE_MAP,l);let j;if(me){R&&J&&t.texStorage2D(e.TEXTURE_CUBE_MAP,le,Le,Ae.width,Ae.height);for(let k=0;k<6;k++){j=oe[k].mipmaps;for(let de=0;de<j.length;de++){const we=j[de];l.format!==yt?_e!==null?R?te&&t.compressedTexSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,de,0,0,we.width,we.height,_e,we.data):t.compressedTexImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,de,Le,we.width,we.height,0,we.data):console.warn("THREE.WebGLRenderer: Attempt to load unsupported compressed texture format in .setTextureCube()"):R?te&&t.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,de,0,0,we.width,we.height,_e,re,we.data):t.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,de,Le,we.width,we.height,0,_e,re,we.data)}}}else{if(j=l.mipmaps,R&&J){j.length>0&&le++;const k=it(oe[0]);t.texStorage2D(e.TEXTURE_CUBE_MAP,le,Le,k.width,k.height)}for(let k=0;k<6;k++)if(Q){R?te&&t.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,0,0,0,oe[k].width,oe[k].height,_e,re,oe[k].data):t.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,0,Le,oe[k].width,oe[k].height,0,_e,re,oe[k].data);for(let de=0;de<j.length;de++){const Xe=j[de].image[k].image;R?te&&t.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,de+1,0,0,Xe.width,Xe.height,_e,re,Xe.data):t.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,de+1,Le,Xe.width,Xe.height,0,_e,re,Xe.data)}}else{R?te&&t.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,0,0,0,_e,re,oe[k]):t.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,0,Le,_e,re,oe[k]);for(let de=0;de<j.length;de++){const we=j[de];R?te&&t.texSubImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,de+1,0,0,_e,re,we.image[k]):t.texImage2D(e.TEXTURE_CUBE_MAP_POSITIVE_X+k,de+1,Le,_e,re,we.image[k])}}}s(l)&&r(e.TEXTURE_CUBE_MAP),B.__version=K.version,l.onUpdate&&l.onUpdate(l)}h.__version=l.version}function ce(h,l,y,G,K,B){const ve=o.convert(y.format,y.colorSpace),ee=o.convert(y.type),he=_(y.internalFormat,ve,ee,y.colorSpace),me=i.get(l),Q=i.get(y);if(Q.__renderTarget=l,!me.__hasExternalTextures){const oe=Math.max(1,l.width>>B),Ae=Math.max(1,l.height>>B);K===e.TEXTURE_3D||K===e.TEXTURE_2D_ARRAY?t.texImage3D(K,B,he,oe,Ae,l.depth,0,ve,ee,null):t.texImage2D(K,B,he,oe,Ae,0,ve,ee,null)}t.bindFramebuffer(e.FRAMEBUFFER,h),pe(l)?f.framebufferTexture2DMultisampleEXT(e.FRAMEBUFFER,G,K,Q.__webglTexture,0,$e(l)):(K===e.TEXTURE_2D||K>=e.TEXTURE_CUBE_MAP_POSITIVE_X&&K<=e.TEXTURE_CUBE_MAP_NEGATIVE_Z)&&e.framebufferTexture2D(e.FRAMEBUFFER,G,K,Q.__webglTexture,B),t.bindFramebuffer(e.FRAMEBUFFER,null)}function Pe(h,l,y){if(e.bindRenderbuffer(e.RENDERBUFFER,h),l.depthBuffer){const G=l.depthTexture,K=G&&G.isDepthTexture?G.type:null,B=m(l.stencilBuffer,K),ve=l.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT,ee=$e(l);pe(l)?f.renderbufferStorageMultisampleEXT(e.RENDERBUFFER,ee,B,l.width,l.height):y?e.renderbufferStorageMultisample(e.RENDERBUFFER,ee,B,l.width,l.height):e.renderbufferStorage(e.RENDERBUFFER,B,l.width,l.height),e.framebufferRenderbuffer(e.FRAMEBUFFER,ve,e.RENDERBUFFER,h)}else{const G=l.textures;for(let K=0;K<G.length;K++){const B=G[K],ve=o.convert(B.format,B.colorSpace),ee=o.convert(B.type),he=_(B.internalFormat,ve,ee,B.colorSpace),me=$e(l);y&&pe(l)===!1?e.renderbufferStorageMultisample(e.RENDERBUFFER,me,he,l.width,l.height):pe(l)?f.renderbufferStorageMultisampleEXT(e.RENDERBUFFER,me,he,l.width,l.height):e.renderbufferStorage(e.RENDERBUFFER,he,l.width,l.height)}}e.bindRenderbuffer(e.RENDERBUFFER,null)}function Se(h,l){if(l&&l.isWebGLCubeRenderTarget)throw new Error("Depth Texture with cube render targets is not supported");if(t.bindFramebuffer(e.FRAMEBUFFER,h),!(l.depthTexture&&l.depthTexture.isDepthTexture))throw new Error("renderTarget.depthTexture must be an instance of THREE.DepthTexture");const G=i.get(l.depthTexture);G.__renderTarget=l,(!G.__webglTexture||l.depthTexture.image.width!==l.width||l.depthTexture.image.height!==l.height)&&(l.depthTexture.image.width=l.width,l.depthTexture.image.height=l.height,l.depthTexture.needsUpdate=!0),Z(l.depthTexture,0);const K=G.__webglTexture,B=$e(l);if(l.depthTexture.format===hi)pe(l)?f.framebufferTexture2DMultisampleEXT(e.FRAMEBUFFER,e.DEPTH_ATTACHMENT,e.TEXTURE_2D,K,0,B):e.framebufferTexture2D(e.FRAMEBUFFER,e.DEPTH_ATTACHMENT,e.TEXTURE_2D,K,0);else if(l.depthTexture.format===wn)pe(l)?f.framebufferTexture2DMultisampleEXT(e.FRAMEBUFFER,e.DEPTH_STENCIL_ATTACHMENT,e.TEXTURE_2D,K,0,B):e.framebufferTexture2D(e.FRAMEBUFFER,e.DEPTH_STENCIL_ATTACHMENT,e.TEXTURE_2D,K,0);else throw new Error("Unknown depthTexture format")}function Oe(h){const l=i.get(h),y=h.isWebGLCubeRenderTarget===!0;if(l.__boundDepthTexture!==h.depthTexture){const G=h.depthTexture;if(l.__depthDisposeCallback&&l.__depthDisposeCallback(),G){const K=()=>{delete l.__boundDepthTexture,delete l.__depthDisposeCallback,G.removeEventListener("dispose",K)};G.addEventListener("dispose",K),l.__depthDisposeCallback=K}l.__boundDepthTexture=G}if(h.depthTexture&&!l.__autoAllocateDepthBuffer){if(y)throw new Error("target.depthTexture not supported in Cube render targets");const G=h.texture.mipmaps;G&&G.length>0?Se(l.__webglFramebuffer[0],h):Se(l.__webglFramebuffer,h)}else if(y){l.__webglDepthbuffer=[];for(let G=0;G<6;G++)if(t.bindFramebuffer(e.FRAMEBUFFER,l.__webglFramebuffer[G]),l.__webglDepthbuffer[G]===void 0)l.__webglDepthbuffer[G]=e.createRenderbuffer(),Pe(l.__webglDepthbuffer[G],h,!1);else{const K=h.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT,B=l.__webglDepthbuffer[G];e.bindRenderbuffer(e.RENDERBUFFER,B),e.framebufferRenderbuffer(e.FRAMEBUFFER,K,e.RENDERBUFFER,B)}}else{const G=h.texture.mipmaps;if(G&&G.length>0?t.bindFramebuffer(e.FRAMEBUFFER,l.__webglFramebuffer[0]):t.bindFramebuffer(e.FRAMEBUFFER,l.__webglFramebuffer),l.__webglDepthbuffer===void 0)l.__webglDepthbuffer=e.createRenderbuffer(),Pe(l.__webglDepthbuffer,h,!1);else{const K=h.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT,B=l.__webglDepthbuffer;e.bindRenderbuffer(e.RENDERBUFFER,B),e.framebufferRenderbuffer(e.FRAMEBUFFER,K,e.RENDERBUFFER,B)}}t.bindFramebuffer(e.FRAMEBUFFER,null)}function pt(h,l,y){const G=i.get(h);l!==void 0&&ce(G.__webglFramebuffer,h,h.texture,e.COLOR_ATTACHMENT0,e.TEXTURE_2D,0),y!==void 0&&Oe(h)}function g(h){const l=h.texture,y=i.get(h),G=i.get(l);h.addEventListener("dispose",P);const K=h.textures,B=h.isWebGLCubeRenderTarget===!0,ve=K.length>1;if(ve||(G.__webglTexture===void 0&&(G.__webglTexture=e.createTexture()),G.__version=l.version,d.memory.textures++),B){y.__webglFramebuffer=[];for(let ee=0;ee<6;ee++)if(l.mipmaps&&l.mipmaps.length>0){y.__webglFramebuffer[ee]=[];for(let he=0;he<l.mipmaps.length;he++)y.__webglFramebuffer[ee][he]=e.createFramebuffer()}else y.__webglFramebuffer[ee]=e.createFramebuffer()}else{if(l.mipmaps&&l.mipmaps.length>0){y.__webglFramebuffer=[];for(let ee=0;ee<l.mipmaps.length;ee++)y.__webglFramebuffer[ee]=e.createFramebuffer()}else y.__webglFramebuffer=e.createFramebuffer();if(ve)for(let ee=0,he=K.length;ee<he;ee++){const me=i.get(K[ee]);me.__webglTexture===void 0&&(me.__webglTexture=e.createTexture(),d.memory.textures++)}if(h.samples>0&&pe(h)===!1){y.__webglMultisampledFramebuffer=e.createFramebuffer(),y.__webglColorRenderbuffer=[],t.bindFramebuffer(e.FRAMEBUFFER,y.__webglMultisampledFramebuffer);for(let ee=0;ee<K.length;ee++){const he=K[ee];y.__webglColorRenderbuffer[ee]=e.createRenderbuffer(),e.bindRenderbuffer(e.RENDERBUFFER,y.__webglColorRenderbuffer[ee]);const me=o.convert(he.format,he.colorSpace),Q=o.convert(he.type),oe=_(he.internalFormat,me,Q,he.colorSpace,h.isXRRenderTarget===!0),Ae=$e(h);e.renderbufferStorageMultisample(e.RENDERBUFFER,Ae,oe,h.width,h.height),e.framebufferRenderbuffer(e.FRAMEBUFFER,e.COLOR_ATTACHMENT0+ee,e.RENDERBUFFER,y.__webglColorRenderbuffer[ee])}e.bindRenderbuffer(e.RENDERBUFFER,null),h.depthBuffer&&(y.__webglDepthRenderbuffer=e.createRenderbuffer(),Pe(y.__webglDepthRenderbuffer,h,!0)),t.bindFramebuffer(e.FRAMEBUFFER,null)}}if(B){t.bindTexture(e.TEXTURE_CUBE_MAP,G.__webglTexture),He(e.TEXTURE_CUBE_MAP,l);for(let ee=0;ee<6;ee++)if(l.mipmaps&&l.mipmaps.length>0)for(let he=0;he<l.mipmaps.length;he++)ce(y.__webglFramebuffer[ee][he],h,l,e.COLOR_ATTACHMENT0,e.TEXTURE_CUBE_MAP_POSITIVE_X+ee,he);else ce(y.__webglFramebuffer[ee],h,l,e.COLOR_ATTACHMENT0,e.TEXTURE_CUBE_MAP_POSITIVE_X+ee,0);s(l)&&r(e.TEXTURE_CUBE_MAP),t.unbindTexture()}else if(ve){for(let ee=0,he=K.length;ee<he;ee++){const me=K[ee],Q=i.get(me);let oe=e.TEXTURE_2D;(h.isWebGL3DRenderTarget||h.isWebGLArrayRenderTarget)&&(oe=h.isWebGL3DRenderTarget?e.TEXTURE_3D:e.TEXTURE_2D_ARRAY),t.bindTexture(oe,Q.__webglTexture),He(oe,me),ce(y.__webglFramebuffer,h,me,e.COLOR_ATTACHMENT0+ee,oe,0),s(me)&&r(oe)}t.unbindTexture()}else{let ee=e.TEXTURE_2D;if((h.isWebGL3DRenderTarget||h.isWebGLArrayRenderTarget)&&(ee=h.isWebGL3DRenderTarget?e.TEXTURE_3D:e.TEXTURE_2D_ARRAY),t.bindTexture(ee,G.__webglTexture),He(ee,l),l.mipmaps&&l.mipmaps.length>0)for(let he=0;he<l.mipmaps.length;he++)ce(y.__webglFramebuffer[he],h,l,e.COLOR_ATTACHMENT0,ee,he);else ce(y.__webglFramebuffer,h,l,e.COLOR_ATTACHMENT0,ee,0);s(l)&&r(ee),t.unbindTexture()}h.depthBuffer&&Oe(h)}function je(h){const l=h.textures;for(let y=0,G=l.length;y<G;y++){const K=l[y];if(s(K)){const B=S(h),ve=i.get(K).__webglTexture;t.bindTexture(B,ve),r(B),t.unbindTexture()}}}const De=[],Re=[];function ue(h){if(h.samples>0){if(pe(h)===!1){const l=h.textures,y=h.width,G=h.height;let K=e.COLOR_BUFFER_BIT;const B=h.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT,ve=i.get(h),ee=l.length>1;if(ee)for(let me=0;me<l.length;me++)t.bindFramebuffer(e.FRAMEBUFFER,ve.__webglMultisampledFramebuffer),e.framebufferRenderbuffer(e.FRAMEBUFFER,e.COLOR_ATTACHMENT0+me,e.RENDERBUFFER,null),t.bindFramebuffer(e.FRAMEBUFFER,ve.__webglFramebuffer),e.framebufferTexture2D(e.DRAW_FRAMEBUFFER,e.COLOR_ATTACHMENT0+me,e.TEXTURE_2D,null,0);t.bindFramebuffer(e.READ_FRAMEBUFFER,ve.__webglMultisampledFramebuffer);const he=h.texture.mipmaps;he&&he.length>0?t.bindFramebuffer(e.DRAW_FRAMEBUFFER,ve.__webglFramebuffer[0]):t.bindFramebuffer(e.DRAW_FRAMEBUFFER,ve.__webglFramebuffer);for(let me=0;me<l.length;me++){if(h.resolveDepthBuffer&&(h.depthBuffer&&(K|=e.DEPTH_BUFFER_BIT),h.stencilBuffer&&h.resolveStencilBuffer&&(K|=e.STENCIL_BUFFER_BIT)),ee){e.framebufferRenderbuffer(e.READ_FRAMEBUFFER,e.COLOR_ATTACHMENT0,e.RENDERBUFFER,ve.__webglColorRenderbuffer[me]);const Q=i.get(l[me]).__webglTexture;e.framebufferTexture2D(e.DRAW_FRAMEBUFFER,e.COLOR_ATTACHMENT0,e.TEXTURE_2D,Q,0)}e.blitFramebuffer(0,0,y,G,0,0,y,G,K,e.NEAREST),b===!0&&(De.length=0,Re.length=0,De.push(e.COLOR_ATTACHMENT0+me),h.depthBuffer&&h.resolveDepthBuffer===!1&&(De.push(B),Re.push(B),e.invalidateFramebuffer(e.DRAW_FRAMEBUFFER,Re)),e.invalidateFramebuffer(e.READ_FRAMEBUFFER,De))}if(t.bindFramebuffer(e.READ_FRAMEBUFFER,null),t.bindFramebuffer(e.DRAW_FRAMEBUFFER,null),ee)for(let me=0;me<l.length;me++){t.bindFramebuffer(e.FRAMEBUFFER,ve.__webglMultisampledFramebuffer),e.framebufferRenderbuffer(e.FRAMEBUFFER,e.COLOR_ATTACHMENT0+me,e.RENDERBUFFER,ve.__webglColorRenderbuffer[me]);const Q=i.get(l[me]).__webglTexture;t.bindFramebuffer(e.FRAMEBUFFER,ve.__webglFramebuffer),e.framebufferTexture2D(e.DRAW_FRAMEBUFFER,e.COLOR_ATTACHMENT0+me,e.TEXTURE_2D,Q,0)}t.bindFramebuffer(e.DRAW_FRAMEBUFFER,ve.__webglMultisampledFramebuffer)}else if(h.depthBuffer&&h.resolveDepthBuffer===!1&&b){const l=h.stencilBuffer?e.DEPTH_STENCIL_ATTACHMENT:e.DEPTH_ATTACHMENT;e.invalidateFramebuffer(e.DRAW_FRAMEBUFFER,[l])}}}function $e(h){return Math.min(a.maxSamples,h.samples)}function pe(h){const l=i.get(h);return h.samples>0&&n.has("WEBGL_multisampled_render_to_texture")===!0&&l.__useRenderToTexture!==!1}function ye(h){const l=d.render.frame;T.get(h)!==l&&(T.set(h,l),h.update())}function ct(h,l){const y=h.colorSpace,G=h.format,K=h.type;return h.isCompressedTexture===!0||h.isVideoTexture===!0||y!==yn&&y!==Zt&&(rt.getTransfer(y)===qe?(G!==yt||K!==Yt)&&console.warn("THREE.WebGLTextures: sRGB encoded textures have to use RGBAFormat and UnsignedByteType."):console.error("THREE.WebGLTextures: Unsupported texture color space:",y)),l}function it(h){return typeof HTMLImageElement<"u"&&h instanceof HTMLImageElement?(M.width=h.naturalWidth||h.width,M.height=h.naturalHeight||h.height):typeof VideoFrame<"u"&&h instanceof VideoFrame?(M.width=h.displayWidth,M.height=h.displayHeight):(M.width=h.width,M.height=h.height),M}this.allocateTextureUnit=X,this.resetTextureUnits=F,this.setTexture2D=Z,this.setTexture2DArray=W,this.setTexture3D=ie,this.setTextureCube=V,this.rebindTextures=pt,this.setupRenderTarget=g,this.updateRenderTargetMipmap=je,this.updateMultisampleRenderTarget=ue,this.setupDepthRenderbuffer=Oe,this.setupFrameBufferTexture=ce,this.useMultisampledRTT=pe}function xd(e,n){function t(i,a=Zt){let o;const d=rt.getTransfer(a);if(i===Yt)return e.UNSIGNED_BYTE;if(i===Yr)return e.UNSIGNED_SHORT_4_4_4_4;if(i===Kr)return e.UNSIGNED_SHORT_5_5_5_1;if(i===ro)return e.UNSIGNED_INT_5_9_9_9_REV;if(i===ao)return e.UNSIGNED_INT_10F_11F_11F_REV;if(i===oo)return e.BYTE;if(i===so)return e.SHORT;if(i===Ln)return e.UNSIGNED_SHORT;if(i===jr)return e.INT;if(i===hn)return e.UNSIGNED_INT;if(i===kt)return e.FLOAT;if(i===Un)return e.HALF_FLOAT;if(i===lo)return e.ALPHA;if(i===co)return e.RGB;if(i===yt)return e.RGBA;if(i===hi)return e.DEPTH_COMPONENT;if(i===wn)return e.DEPTH_STENCIL;if(i===fo)return e.RED;if(i===$r)return e.RED_INTEGER;if(i===uo)return e.RG;if(i===Qr)return e.RG_INTEGER;if(i===Jr)return e.RGBA_INTEGER;if(i===Vn||i===zn||i===kn||i===Wn)if(d===qe)if(o=n.get("WEBGL_compressed_texture_s3tc_srgb"),o!==null){if(i===Vn)return o.COMPRESSED_SRGB_S3TC_DXT1_EXT;if(i===zn)return o.COMPRESSED_SRGB_ALPHA_S3TC_DXT1_EXT;if(i===kn)return o.COMPRESSED_SRGB_ALPHA_S3TC_DXT3_EXT;if(i===Wn)return o.COMPRESSED_SRGB_ALPHA_S3TC_DXT5_EXT}else return null;else if(o=n.get("WEBGL_compressed_texture_s3tc"),o!==null){if(i===Vn)return o.COMPRESSED_RGB_S3TC_DXT1_EXT;if(i===zn)return o.COMPRESSED_RGBA_S3TC_DXT1_EXT;if(i===kn)return o.COMPRESSED_RGBA_S3TC_DXT3_EXT;if(i===Wn)return o.COMPRESSED_RGBA_S3TC_DXT5_EXT}else return null;if(i===bi||i===Ci||i===Pi||i===wi)if(o=n.get("WEBGL_compressed_texture_pvrtc"),o!==null){if(i===bi)return o.COMPRESSED_RGB_PVRTC_4BPPV1_IMG;if(i===Ci)return o.COMPRESSED_RGB_PVRTC_2BPPV1_IMG;if(i===Pi)return o.COMPRESSED_RGBA_PVRTC_4BPPV1_IMG;if(i===wi)return o.COMPRESSED_RGBA_PVRTC_2BPPV1_IMG}else return null;if(i===Di||i===Li||i===Ui)if(o=n.get("WEBGL_compressed_texture_etc"),o!==null){if(i===Di||i===Li)return d===qe?o.COMPRESSED_SRGB8_ETC2:o.COMPRESSED_RGB8_ETC2;if(i===Ui)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ETC2_EAC:o.COMPRESSED_RGBA8_ETC2_EAC}else return null;if(i===yi||i===Ii||i===Ni||i===Oi||i===Fi||i===Bi||i===Hi||i===Gi||i===Vi||i===zi||i===ki||i===Wi||i===Xi||i===Yi)if(o=n.get("WEBGL_compressed_texture_astc"),o!==null){if(i===yi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_4x4_KHR:o.COMPRESSED_RGBA_ASTC_4x4_KHR;if(i===Ii)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_5x4_KHR:o.COMPRESSED_RGBA_ASTC_5x4_KHR;if(i===Ni)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_5x5_KHR:o.COMPRESSED_RGBA_ASTC_5x5_KHR;if(i===Oi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_6x5_KHR:o.COMPRESSED_RGBA_ASTC_6x5_KHR;if(i===Fi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_6x6_KHR:o.COMPRESSED_RGBA_ASTC_6x6_KHR;if(i===Bi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_8x5_KHR:o.COMPRESSED_RGBA_ASTC_8x5_KHR;if(i===Hi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_8x6_KHR:o.COMPRESSED_RGBA_ASTC_8x6_KHR;if(i===Gi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_8x8_KHR:o.COMPRESSED_RGBA_ASTC_8x8_KHR;if(i===Vi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_10x5_KHR:o.COMPRESSED_RGBA_ASTC_10x5_KHR;if(i===zi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_10x6_KHR:o.COMPRESSED_RGBA_ASTC_10x6_KHR;if(i===ki)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_10x8_KHR:o.COMPRESSED_RGBA_ASTC_10x8_KHR;if(i===Wi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_10x10_KHR:o.COMPRESSED_RGBA_ASTC_10x10_KHR;if(i===Xi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_12x10_KHR:o.COMPRESSED_RGBA_ASTC_12x10_KHR;if(i===Yi)return d===qe?o.COMPRESSED_SRGB8_ALPHA8_ASTC_12x12_KHR:o.COMPRESSED_RGBA_ASTC_12x12_KHR}else return null;if(i===Ki||i===qi||i===Zi)if(o=n.get("EXT_texture_compression_bptc"),o!==null){if(i===Ki)return d===qe?o.COMPRESSED_SRGB_ALPHA_BPTC_UNORM_EXT:o.COMPRESSED_RGBA_BPTC_UNORM_EXT;if(i===qi)return o.COMPRESSED_RGB_BPTC_SIGNED_FLOAT_EXT;if(i===Zi)return o.COMPRESSED_RGB_BPTC_UNSIGNED_FLOAT_EXT}else return null;if(i===ji||i===$i||i===Qi||i===Ji)if(o=n.get("EXT_texture_compression_rgtc"),o!==null){if(i===ji)return o.COMPRESSED_RED_RGTC1_EXT;if(i===$i)return o.COMPRESSED_SIGNED_RED_RGTC1_EXT;if(i===Qi)return o.COMPRESSED_RED_GREEN_RGTC2_EXT;if(i===Ji)return o.COMPRESSED_SIGNED_RED_GREEN_RGTC2_EXT}else return null;return i===pn?e.UNSIGNED_INT_24_8:e[i]!==void 0?e[i]:null}return{convert:t}}const Ad=`
void main() {

	gl_Position = vec4( position, 1.0 );

}`,Rd=`
uniform sampler2DArray depthColor;
uniform float depthWidth;
uniform float depthHeight;

void main() {

	vec2 coord = vec2( gl_FragCoord.x / depthWidth, gl_FragCoord.y / depthHeight );

	if ( coord.x >= 1.0 ) {

		gl_FragDepth = texture( depthColor, vec3( coord.x - 1.0, coord.y, 1 ) ).r;

	} else {

		gl_FragDepth = texture( depthColor, vec3( coord.x, coord.y, 0 ) ).r;

	}

}`;class bd{constructor(){this.texture=null,this.mesh=null,this.depthNear=0,this.depthFar=0}init(n,t){if(this.texture===null){const i=new qr(n.texture);(n.depthNear!==t.depthNear||n.depthFar!==t.depthFar)&&(this.depthNear=n.depthNear,this.depthFar=n.depthFar),this.texture=i}}getMesh(n){if(this.texture!==null&&this.mesh===null){const t=n.cameras[0].viewport,i=new Ot({vertexShader:Ad,fragmentShader:Rd,uniforms:{depthColor:{value:this.texture},depthWidth:{value:t.z},depthHeight:{value:t.w}}});this.mesh=new It(new Zr(20,20),i)}return this.mesh}reset(){this.texture=null,this.mesh=null}getDepthTexture(){return this.texture}}class Cd extends Aa{constructor(n,t){super();const i=this;let a=null,o=1,d=null,f="local-floor",b=1,M=null,T=null,v=null,E=null,x=null,N=null;const U=typeof XRWebGLBinding<"u",s=new bd,r={},S=t.getContextAttributes();let _=null,m=null;const D=[],A=[],P=new Ye;let H=null;const p=new bn;p.viewport=new ot;const u=new bn;u.viewport=new ot;const C=[p,u],F=new Ra;let X=null,Y=null;this.cameraAutoUpdate=!0,this.enabled=!1,this.isPresenting=!1,this.getController=function(z){let q=D[z];return q===void 0&&(q=new Hn,D[z]=q),q.getTargetRaySpace()},this.getControllerGrip=function(z){let q=D[z];return q===void 0&&(q=new Hn,D[z]=q),q.getGripSpace()},this.getHand=function(z){let q=D[z];return q===void 0&&(q=new Hn,D[z]=q),q.getHandSpace()};function Z(z){const q=A.indexOf(z.inputSource);if(q===-1)return;const ce=D[q];ce!==void 0&&(ce.update(z.inputSource,z.frame,M||d),ce.dispatchEvent({type:z.type,data:z.inputSource}))}function W(){a.removeEventListener("select",Z),a.removeEventListener("selectstart",Z),a.removeEventListener("selectend",Z),a.removeEventListener("squeeze",Z),a.removeEventListener("squeezestart",Z),a.removeEventListener("squeezeend",Z),a.removeEventListener("end",W),a.removeEventListener("inputsourceschange",ie);for(let z=0;z<D.length;z++){const q=A[z];q!==null&&(A[z]=null,D[z].disconnect(q))}X=null,Y=null,s.reset();for(const z in r)delete r[z];n.setRenderTarget(_),x=null,E=null,v=null,a=null,m=null,ke.stop(),i.isPresenting=!1,n.setPixelRatio(H),n.setSize(P.width,P.height,!1),i.dispatchEvent({type:"sessionend"})}this.setFramebufferScaleFactor=function(z){o=z,i.isPresenting===!0&&console.warn("THREE.WebXRManager: Cannot change framebuffer scale while presenting.")},this.setReferenceSpaceType=function(z){f=z,i.isPresenting===!0&&console.warn("THREE.WebXRManager: Cannot change reference space type while presenting.")},this.getReferenceSpace=function(){return M||d},this.setReferenceSpace=function(z){M=z},this.getBaseLayer=function(){return E!==null?E:x},this.getBinding=function(){return v===null&&U&&(v=new XRWebGLBinding(a,t)),v},this.getFrame=function(){return N},this.getSession=function(){return a},this.setSession=async function(z){if(a=z,a!==null){if(_=n.getRenderTarget(),a.addEventListener("select",Z),a.addEventListener("selectstart",Z),a.addEventListener("selectend",Z),a.addEventListener("squeeze",Z),a.addEventListener("squeezestart",Z),a.addEventListener("squeezeend",Z),a.addEventListener("end",W),a.addEventListener("inputsourceschange",ie),S.xrCompatible!==!0&&await t.makeXRCompatible(),H=n.getPixelRatio(),n.getSize(P),U&&"createProjectionLayer"in XRWebGLBinding.prototype){let ce=null,Pe=null,Se=null;S.depth&&(Se=S.stencil?t.DEPTH24_STENCIL8:t.DEPTH_COMPONENT24,ce=S.stencil?wn:hi,Pe=S.stencil?pn:hn);const Oe={colorFormat:t.RGBA8,depthFormat:Se,scaleFactor:o};v=this.getBinding(),E=v.createProjectionLayer(Oe),a.updateRenderState({layers:[E]}),n.setPixelRatio(1),n.setSize(E.textureWidth,E.textureHeight,!1),m=new nn(E.textureWidth,E.textureHeight,{format:yt,type:Yt,depthTexture:new zr(E.textureWidth,E.textureHeight,Pe,void 0,void 0,void 0,void 0,void 0,void 0,ce),stencilBuffer:S.stencil,colorSpace:n.outputColorSpace,samples:S.antialias?4:0,resolveDepthBuffer:E.ignoreDepthValues===!1,resolveStencilBuffer:E.ignoreDepthValues===!1})}else{const ce={antialias:S.antialias,alpha:!0,depth:S.depth,stencil:S.stencil,framebufferScaleFactor:o};x=new XRWebGLLayer(a,t,ce),a.updateRenderState({baseLayer:x}),n.setPixelRatio(1),n.setSize(x.framebufferWidth,x.framebufferHeight,!1),m=new nn(x.framebufferWidth,x.framebufferHeight,{format:yt,type:Yt,colorSpace:n.outputColorSpace,stencilBuffer:S.stencil,resolveDepthBuffer:x.ignoreDepthValues===!1,resolveStencilBuffer:x.ignoreDepthValues===!1})}m.isXRRenderTarget=!0,this.setFoveation(b),M=null,d=await a.requestReferenceSpace(f),ke.setContext(a),ke.start(),i.isPresenting=!0,i.dispatchEvent({type:"sessionstart"})}},this.getEnvironmentBlendMode=function(){if(a!==null)return a.environmentBlendMode},this.getDepthTexture=function(){return s.getDepthTexture()};function ie(z){for(let q=0;q<z.removed.length;q++){const ce=z.removed[q],Pe=A.indexOf(ce);Pe>=0&&(A[Pe]=null,D[Pe].disconnect(ce))}for(let q=0;q<z.added.length;q++){const ce=z.added[q];let Pe=A.indexOf(ce);if(Pe===-1){for(let Oe=0;Oe<D.length;Oe++)if(Oe>=A.length){A.push(ce),Pe=Oe;break}else if(A[Oe]===null){A[Oe]=ce,Pe=Oe;break}if(Pe===-1)break}const Se=D[Pe];Se&&Se.connect(ce)}}const V=new Ce,ge=new Ce;function Te(z,q,ce){V.setFromMatrixPosition(q.matrixWorld),ge.setFromMatrixPosition(ce.matrixWorld);const Pe=V.distanceTo(ge),Se=q.projectionMatrix.elements,Oe=ce.projectionMatrix.elements,pt=Se[14]/(Se[10]-1),g=Se[14]/(Se[10]+1),je=(Se[9]+1)/Se[5],De=(Se[9]-1)/Se[5],Re=(Se[8]-1)/Se[0],ue=(Oe[8]+1)/Oe[0],$e=pt*Re,pe=pt*ue,ye=Pe/(-Re+ue),ct=ye*-Re;if(q.matrixWorld.decompose(z.position,z.quaternion,z.scale),z.translateX(ct),z.translateZ(ye),z.matrixWorld.compose(z.position,z.quaternion,z.scale),z.matrixWorldInverse.copy(z.matrixWorld).invert(),Se[10]===-1)z.projectionMatrix.copy(q.projectionMatrix),z.projectionMatrixInverse.copy(q.projectionMatrixInverse);else{const it=pt+ye,h=g+ye,l=$e-ct,y=pe+(Pe-ct),G=je*g/h*it,K=De*g/h*it;z.projectionMatrix.makePerspective(l,y,G,K,it,h),z.projectionMatrixInverse.copy(z.projectionMatrix).invert()}}function Ue(z,q){q===null?z.matrixWorld.copy(z.matrix):z.matrixWorld.multiplyMatrices(q.matrixWorld,z.matrix),z.matrixWorldInverse.copy(z.matrixWorld).invert()}this.updateCamera=function(z){if(a===null)return;let q=z.near,ce=z.far;s.texture!==null&&(s.depthNear>0&&(q=s.depthNear),s.depthFar>0&&(ce=s.depthFar)),F.near=u.near=p.near=q,F.far=u.far=p.far=ce,(X!==F.near||Y!==F.far)&&(a.updateRenderState({depthNear:F.near,depthFar:F.far}),X=F.near,Y=F.far),F.layers.mask=z.layers.mask|6,p.layers.mask=F.layers.mask&3,u.layers.mask=F.layers.mask&5;const Pe=z.parent,Se=F.cameras;Ue(F,Pe);for(let Oe=0;Oe<Se.length;Oe++)Ue(Se[Oe],Pe);Se.length===2?Te(F,p,u):F.projectionMatrix.copy(p.projectionMatrix),He(z,F,Pe)};function He(z,q,ce){ce===null?z.matrix.copy(q.matrixWorld):(z.matrix.copy(ce.matrixWorld),z.matrix.invert(),z.matrix.multiply(q.matrixWorld)),z.matrix.decompose(z.position,z.quaternion,z.scale),z.updateMatrixWorld(!0),z.projectionMatrix.copy(q.projectionMatrix),z.projectionMatrixInverse.copy(q.projectionMatrixInverse),z.isPerspectiveCamera&&(z.fov=ba*2*Math.atan(1/z.projectionMatrix.elements[5]),z.zoom=1)}this.getCamera=function(){return F},this.getFoveation=function(){if(!(E===null&&x===null))return b},this.setFoveation=function(z){b=z,E!==null&&(E.fixedFoveation=z),x!==null&&x.fixedFoveation!==void 0&&(x.fixedFoveation=z)},this.hasDepthSensing=function(){return s.texture!==null},this.getDepthSensingMesh=function(){return s.getMesh(F)},this.getCameraTexture=function(z){return r[z]};let nt=null;function et(z,q){if(T=q.getViewerPose(M||d),N=q,T!==null){const ce=T.views;x!==null&&(n.setRenderTargetFramebuffer(m,x.framebuffer),n.setRenderTarget(m));let Pe=!1;ce.length!==F.cameras.length&&(F.cameras.length=0,Pe=!0);for(let g=0;g<ce.length;g++){const je=ce[g];let De=null;if(x!==null)De=x.getViewport(je);else{const ue=v.getViewSubImage(E,je);De=ue.viewport,g===0&&(n.setRenderTargetTextures(m,ue.colorTexture,ue.depthStencilTexture),n.setRenderTarget(m))}let Re=C[g];Re===void 0&&(Re=new bn,Re.layers.enable(g),Re.viewport=new ot,C[g]=Re),Re.matrix.fromArray(je.transform.matrix),Re.matrix.decompose(Re.position,Re.quaternion,Re.scale),Re.projectionMatrix.fromArray(je.projectionMatrix),Re.projectionMatrixInverse.copy(Re.projectionMatrix).invert(),Re.viewport.set(De.x,De.y,De.width,De.height),g===0&&(F.matrix.copy(Re.matrix),F.matrix.decompose(F.position,F.quaternion,F.scale)),Pe===!0&&F.cameras.push(Re)}const Se=a.enabledFeatures;if(Se&&Se.includes("depth-sensing")&&a.depthUsage=="gpu-optimized"&&U){v=i.getBinding();const g=v.getDepthInformation(ce[0]);g&&g.isValid&&g.texture&&s.init(g,a.renderState)}if(Se&&Se.includes("camera-access")&&U){n.state.unbindTexture(),v=i.getBinding();for(let g=0;g<ce.length;g++){const je=ce[g].camera;if(je){let De=r[je];De||(De=new qr,r[je]=De);const Re=v.getCameraImage(je);De.sourceTexture=Re}}}}for(let ce=0;ce<D.length;ce++){const Pe=A[ce],Se=D[ce];Pe!==null&&Se!==void 0&&Se.update(Pe,q,M||d)}nt&&nt(z,q),q.detectedPlanes&&i.dispatchEvent({type:"planesdetected",data:q}),N=null}const ke=new sa;ke.setAnimationLoop(et),this.setAnimationLoop=function(z){nt=z},this.dispose=function(){}}}const Gt=new ia,Pd=new tn;function wd(e,n){function t(s,r){s.matrixAutoUpdate===!0&&s.updateMatrix(),r.value.copy(s.matrix)}function i(s,r){r.color.getRGB(s.fogColor.value,ta(e)),r.isFog?(s.fogNear.value=r.near,s.fogFar.value=r.far):r.isFogExp2&&(s.fogDensity.value=r.density)}function a(s,r,S,_,m){r.isMeshBasicMaterial||r.isMeshLambertMaterial?o(s,r):r.isMeshToonMaterial?(o(s,r),v(s,r)):r.isMeshPhongMaterial?(o(s,r),T(s,r)):r.isMeshStandardMaterial?(o(s,r),E(s,r),r.isMeshPhysicalMaterial&&x(s,r,m)):r.isMeshMatcapMaterial?(o(s,r),N(s,r)):r.isMeshDepthMaterial?o(s,r):r.isMeshDistanceMaterial?(o(s,r),U(s,r)):r.isMeshNormalMaterial?o(s,r):r.isLineBasicMaterial?(d(s,r),r.isLineDashedMaterial&&f(s,r)):r.isPointsMaterial?b(s,r,S,_):r.isSpriteMaterial?M(s,r):r.isShadowMaterial?(s.color.value.copy(r.color),s.opacity.value=r.opacity):r.isShaderMaterial&&(r.uniformsNeedUpdate=!1)}function o(s,r){s.opacity.value=r.opacity,r.color&&s.diffuse.value.copy(r.color),r.emissive&&s.emissive.value.copy(r.emissive).multiplyScalar(r.emissiveIntensity),r.map&&(s.map.value=r.map,t(r.map,s.mapTransform)),r.alphaMap&&(s.alphaMap.value=r.alphaMap,t(r.alphaMap,s.alphaMapTransform)),r.bumpMap&&(s.bumpMap.value=r.bumpMap,t(r.bumpMap,s.bumpMapTransform),s.bumpScale.value=r.bumpScale,r.side===At&&(s.bumpScale.value*=-1)),r.normalMap&&(s.normalMap.value=r.normalMap,t(r.normalMap,s.normalMapTransform),s.normalScale.value.copy(r.normalScale),r.side===At&&s.normalScale.value.negate()),r.displacementMap&&(s.displacementMap.value=r.displacementMap,t(r.displacementMap,s.displacementMapTransform),s.displacementScale.value=r.displacementScale,s.displacementBias.value=r.displacementBias),r.emissiveMap&&(s.emissiveMap.value=r.emissiveMap,t(r.emissiveMap,s.emissiveMapTransform)),r.specularMap&&(s.specularMap.value=r.specularMap,t(r.specularMap,s.specularMapTransform)),r.alphaTest>0&&(s.alphaTest.value=r.alphaTest);const S=n.get(r),_=S.envMap,m=S.envMapRotation;_&&(s.envMap.value=_,Gt.copy(m),Gt.x*=-1,Gt.y*=-1,Gt.z*=-1,_.isCubeTexture&&_.isRenderTargetTexture===!1&&(Gt.y*=-1,Gt.z*=-1),s.envMapRotation.value.setFromMatrix4(Pd.makeRotationFromEuler(Gt)),s.flipEnvMap.value=_.isCubeTexture&&_.isRenderTargetTexture===!1?-1:1,s.reflectivity.value=r.reflectivity,s.ior.value=r.ior,s.refractionRatio.value=r.refractionRatio),r.lightMap&&(s.lightMap.value=r.lightMap,s.lightMapIntensity.value=r.lightMapIntensity,t(r.lightMap,s.lightMapTransform)),r.aoMap&&(s.aoMap.value=r.aoMap,s.aoMapIntensity.value=r.aoMapIntensity,t(r.aoMap,s.aoMapTransform))}function d(s,r){s.diffuse.value.copy(r.color),s.opacity.value=r.opacity,r.map&&(s.map.value=r.map,t(r.map,s.mapTransform))}function f(s,r){s.dashSize.value=r.dashSize,s.totalSize.value=r.dashSize+r.gapSize,s.scale.value=r.scale}function b(s,r,S,_){s.diffuse.value.copy(r.color),s.opacity.value=r.opacity,s.size.value=r.size*S,s.scale.value=_*.5,r.map&&(s.map.value=r.map,t(r.map,s.uvTransform)),r.alphaMap&&(s.alphaMap.value=r.alphaMap,t(r.alphaMap,s.alphaMapTransform)),r.alphaTest>0&&(s.alphaTest.value=r.alphaTest)}function M(s,r){s.diffuse.value.copy(r.color),s.opacity.value=r.opacity,s.rotation.value=r.rotation,r.map&&(s.map.value=r.map,t(r.map,s.mapTransform)),r.alphaMap&&(s.alphaMap.value=r.alphaMap,t(r.alphaMap,s.alphaMapTransform)),r.alphaTest>0&&(s.alphaTest.value=r.alphaTest)}function T(s,r){s.specular.value.copy(r.specular),s.shininess.value=Math.max(r.shininess,1e-4)}function v(s,r){r.gradientMap&&(s.gradientMap.value=r.gradientMap)}function E(s,r){s.metalness.value=r.metalness,r.metalnessMap&&(s.metalnessMap.value=r.metalnessMap,t(r.metalnessMap,s.metalnessMapTransform)),s.roughness.value=r.roughness,r.roughnessMap&&(s.roughnessMap.value=r.roughnessMap,t(r.roughnessMap,s.roughnessMapTransform)),r.envMap&&(s.envMapIntensity.value=r.envMapIntensity)}function x(s,r,S){s.ior.value=r.ior,r.sheen>0&&(s.sheenColor.value.copy(r.sheenColor).multiplyScalar(r.sheen),s.sheenRoughness.value=r.sheenRoughness,r.sheenColorMap&&(s.sheenColorMap.value=r.sheenColorMap,t(r.sheenColorMap,s.sheenColorMapTransform)),r.sheenRoughnessMap&&(s.sheenRoughnessMap.value=r.sheenRoughnessMap,t(r.sheenRoughnessMap,s.sheenRoughnessMapTransform))),r.clearcoat>0&&(s.clearcoat.value=r.clearcoat,s.clearcoatRoughness.value=r.clearcoatRoughness,r.clearcoatMap&&(s.clearcoatMap.value=r.clearcoatMap,t(r.clearcoatMap,s.clearcoatMapTransform)),r.clearcoatRoughnessMap&&(s.clearcoatRoughnessMap.value=r.clearcoatRoughnessMap,t(r.clearcoatRoughnessMap,s.clearcoatRoughnessMapTransform)),r.clearcoatNormalMap&&(s.clearcoatNormalMap.value=r.clearcoatNormalMap,t(r.clearcoatNormalMap,s.clearcoatNormalMapTransform),s.clearcoatNormalScale.value.copy(r.clearcoatNormalScale),r.side===At&&s.clearcoatNormalScale.value.negate())),r.dispersion>0&&(s.dispersion.value=r.dispersion),r.iridescence>0&&(s.iridescence.value=r.iridescence,s.iridescenceIOR.value=r.iridescenceIOR,s.iridescenceThicknessMinimum.value=r.iridescenceThicknessRange[0],s.iridescenceThicknessMaximum.value=r.iridescenceThicknessRange[1],r.iridescenceMap&&(s.iridescenceMap.value=r.iridescenceMap,t(r.iridescenceMap,s.iridescenceMapTransform)),r.iridescenceThicknessMap&&(s.iridescenceThicknessMap.value=r.iridescenceThicknessMap,t(r.iridescenceThicknessMap,s.iridescenceThicknessMapTransform))),r.transmission>0&&(s.transmission.value=r.transmission,s.transmissionSamplerMap.value=S.texture,s.transmissionSamplerSize.value.set(S.width,S.height),r.transmissionMap&&(s.transmissionMap.value=r.transmissionMap,t(r.transmissionMap,s.transmissionMapTransform)),s.thickness.value=r.thickness,r.thicknessMap&&(s.thicknessMap.value=r.thicknessMap,t(r.thicknessMap,s.thicknessMapTransform)),s.attenuationDistance.value=r.attenuationDistance,s.attenuationColor.value.copy(r.attenuationColor)),r.anisotropy>0&&(s.anisotropyVector.value.set(r.anisotropy*Math.cos(r.anisotropyRotation),r.anisotropy*Math.sin(r.anisotropyRotation)),r.anisotropyMap&&(s.anisotropyMap.value=r.anisotropyMap,t(r.anisotropyMap,s.anisotropyMapTransform))),s.specularIntensity.value=r.specularIntensity,s.specularColor.value.copy(r.specularColor),r.specularColorMap&&(s.specularColorMap.value=r.specularColorMap,t(r.specularColorMap,s.specularColorMapTransform)),r.specularIntensityMap&&(s.specularIntensityMap.value=r.specularIntensityMap,t(r.specularIntensityMap,s.specularIntensityMapTransform))}function N(s,r){r.matcap&&(s.matcap.value=r.matcap)}function U(s,r){const S=n.get(r).light;s.referencePosition.value.setFromMatrixPosition(S.matrixWorld),s.nearDistance.value=S.shadow.camera.near,s.farDistance.value=S.shadow.camera.far}return{refreshFogUniforms:i,refreshMaterialUniforms:a}}function Dd(e,n,t,i){let a={},o={},d=[];const f=e.getParameter(e.MAX_UNIFORM_BUFFER_BINDINGS);function b(S,_){const m=_.program;i.uniformBlockBinding(S,m)}function M(S,_){let m=a[S.id];m===void 0&&(N(S),m=T(S),a[S.id]=m,S.addEventListener("dispose",s));const D=_.program;i.updateUBOMapping(S,D);const A=n.render.frame;o[S.id]!==A&&(E(S),o[S.id]=A)}function T(S){const _=v();S.__bindingPointIndex=_;const m=e.createBuffer(),D=S.__size,A=S.usage;return e.bindBuffer(e.UNIFORM_BUFFER,m),e.bufferData(e.UNIFORM_BUFFER,D,A),e.bindBuffer(e.UNIFORM_BUFFER,null),e.bindBufferBase(e.UNIFORM_BUFFER,_,m),m}function v(){for(let S=0;S<f;S++)if(d.indexOf(S)===-1)return d.push(S),S;return console.error("THREE.WebGLRenderer: Maximum number of simultaneously usable uniforms groups reached."),0}function E(S){const _=a[S.id],m=S.uniforms,D=S.__cache;e.bindBuffer(e.UNIFORM_BUFFER,_);for(let A=0,P=m.length;A<P;A++){const H=Array.isArray(m[A])?m[A]:[m[A]];for(let p=0,u=H.length;p<u;p++){const C=H[p];if(x(C,A,p,D)===!0){const F=C.__offset,X=Array.isArray(C.value)?C.value:[C.value];let Y=0;for(let Z=0;Z<X.length;Z++){const W=X[Z],ie=U(W);typeof W=="number"||typeof W=="boolean"?(C.__data[0]=W,e.bufferSubData(e.UNIFORM_BUFFER,F+Y,C.__data)):W.isMatrix3?(C.__data[0]=W.elements[0],C.__data[1]=W.elements[1],C.__data[2]=W.elements[2],C.__data[3]=0,C.__data[4]=W.elements[3],C.__data[5]=W.elements[4],C.__data[6]=W.elements[5],C.__data[7]=0,C.__data[8]=W.elements[6],C.__data[9]=W.elements[7],C.__data[10]=W.elements[8],C.__data[11]=0):(W.toArray(C.__data,Y),Y+=ie.storage/Float32Array.BYTES_PER_ELEMENT)}e.bufferSubData(e.UNIFORM_BUFFER,F,C.__data)}}}e.bindBuffer(e.UNIFORM_BUFFER,null)}function x(S,_,m,D){const A=S.value,P=_+"_"+m;if(D[P]===void 0)return typeof A=="number"||typeof A=="boolean"?D[P]=A:D[P]=A.clone(),!0;{const H=D[P];if(typeof A=="number"||typeof A=="boolean"){if(H!==A)return D[P]=A,!0}else if(H.equals(A)===!1)return H.copy(A),!0}return!1}function N(S){const _=S.uniforms;let m=0;const D=16;for(let P=0,H=_.length;P<H;P++){const p=Array.isArray(_[P])?_[P]:[_[P]];for(let u=0,C=p.length;u<C;u++){const F=p[u],X=Array.isArray(F.value)?F.value:[F.value];for(let Y=0,Z=X.length;Y<Z;Y++){const W=X[Y],ie=U(W),V=m%D,ge=V%ie.boundary,Te=V+ge;m+=ge,Te!==0&&D-Te<ie.storage&&(m+=D-Te),F.__data=new Float32Array(ie.storage/Float32Array.BYTES_PER_ELEMENT),F.__offset=m,m+=ie.storage}}}const A=m%D;return A>0&&(m+=D-A),S.__size=m,S.__cache={},this}function U(S){const _={boundary:0,storage:0};return typeof S=="number"||typeof S=="boolean"?(_.boundary=4,_.storage=4):S.isVector2?(_.boundary=8,_.storage=8):S.isVector3||S.isColor?(_.boundary=16,_.storage=12):S.isVector4?(_.boundary=16,_.storage=16):S.isMatrix3?(_.boundary=48,_.storage=48):S.isMatrix4?(_.boundary=64,_.storage=64):S.isTexture?console.warn("THREE.WebGLRenderer: Texture samplers can not be part of an uniforms group."):console.warn("THREE.WebGLRenderer: Unsupported uniform value type.",S),_}function s(S){const _=S.target;_.removeEventListener("dispose",s);const m=d.indexOf(_.__bindingPointIndex);d.splice(m,1),e.deleteBuffer(a[_.id]),delete a[_.id],delete o[_.id]}function r(){for(const S in a)e.deleteBuffer(a[S]);d=[],a={},o={}}return{bind:b,update:M,dispose:r}}class jd{constructor(n={}){const{canvas:t=Ma(),context:i=null,depth:a=!0,stencil:o=!1,alpha:d=!1,antialias:f=!1,premultipliedAlpha:b=!0,preserveDrawingBuffer:M=!1,powerPreference:T="default",failIfMajorPerformanceCaveat:v=!1,reversedDepthBuffer:E=!1}=n;this.isWebGLRenderer=!0;let x;if(i!==null){if(typeof WebGLRenderingContext<"u"&&i instanceof WebGLRenderingContext)throw new Error("THREE.WebGLRenderer: WebGL 1 is not supported since r163.");x=i.getContextAttributes().alpha}else x=d;const N=new Uint32Array(4),U=new Int32Array(4);let s=null,r=null;const S=[],_=[];this.domElement=t,this.debug={checkShaderErrors:!0,onShaderError:null},this.autoClear=!0,this.autoClearColor=!0,this.autoClearDepth=!0,this.autoClearStencil=!0,this.sortObjects=!0,this.clippingPlanes=[],this.localClippingEnabled=!1,this.toneMapping=Nt,this.toneMappingExposure=1,this.transmissionResolutionScale=1;const m=this;let D=!1;this._outputColorSpace=ti;let A=0,P=0,H=null,p=-1,u=null;const C=new ot,F=new ot;let X=null;const Y=new Ze(0);let Z=0,W=t.width,ie=t.height,V=1,ge=null,Te=null;const Ue=new ot(0,0,W,ie),He=new ot(0,0,W,ie);let nt=!1;const et=new Vr;let ke=!1,z=!1;const q=new tn,ce=new Ce,Pe=new ot,Se={background:null,fog:null,environment:null,overrideMaterial:null,isScene:!0};let Oe=!1;function pt(){return H===null?V:1}let g=i;function je(c,w){return t.getContext(c,w)}try{const c={alpha:!0,depth:a,stencil:o,antialias:f,premultipliedAlpha:b,preserveDrawingBuffer:M,powerPreference:T,failIfMajorPerformanceCaveat:v};if("setAttribute"in t&&t.setAttribute("data-engine",`three.js r${Ta}`),t.addEventListener("webglcontextlost",te,!1),t.addEventListener("webglcontextrestored",le,!1),t.addEventListener("webglcontextcreationerror",j,!1),g===null){const w="webgl2";if(g=je(w,c),g===null)throw je(w)?new Error("Error creating WebGL context with your selected attributes."):new Error("Error creating WebGL context.")}}catch(c){throw console.error("THREE.WebGLRenderer: "+c.message),c}let De,Re,ue,$e,pe,ye,ct,it,h,l,y,G,K,B,ve,ee,he,me,Q,oe,Ae,_e,re,Le;function R(){De=new Gc(g),De.init(),_e=new xd(g,De),Re=new yc(g,De,n,_e),ue=new Md(g,De),Re.reversedDepthBuffer&&E&&ue.buffers.depth.setReversed(!0),$e=new kc(g),pe=new ld,ye=new Td(g,De,ue,pe,Re,_e,$e),ct=new Nc(m),it=new Hc(m),h=new Zo(g),re=new Lc(g,h),l=new Vc(g,h,$e,re),y=new Xc(g,l,h,$e),Q=new Wc(g,Re,ye),ee=new Ic(pe),G=new sd(m,ct,it,De,Re,re,ee),K=new wd(m,pe),B=new fd,ve=new _d(De),me=new Dc(m,ct,it,ue,y,x,b),he=new Sd(m,y,Re),Le=new Dd(g,$e,Re,ue),oe=new Uc(g,De,$e),Ae=new zc(g,De,$e),$e.programs=G.programs,m.capabilities=Re,m.extensions=De,m.properties=pe,m.renderLists=B,m.shadowMap=he,m.state=ue,m.info=$e}R();const J=new Cd(m,g);this.xr=J,this.getContext=function(){return g},this.getContextAttributes=function(){return g.getContextAttributes()},this.forceContextLoss=function(){const c=De.get("WEBGL_lose_context");c&&c.loseContext()},this.forceContextRestore=function(){const c=De.get("WEBGL_lose_context");c&&c.restoreContext()},this.getPixelRatio=function(){return V},this.setPixelRatio=function(c){c!==void 0&&(V=c,this.setSize(W,ie,!1))},this.getSize=function(c){return c.set(W,ie)},this.setSize=function(c,w,I=!0){if(J.isPresenting){console.warn("THREE.WebGLRenderer: Can't change size while VR device is presenting.");return}W=c,ie=w,t.width=Math.floor(c*V),t.height=Math.floor(w*V),I===!0&&(t.style.width=c+"px",t.style.height=w+"px"),this.setViewport(0,0,c,w)},this.getDrawingBufferSize=function(c){return c.set(W*V,ie*V).floor()},this.setDrawingBufferSize=function(c,w,I){W=c,ie=w,V=I,t.width=Math.floor(c*I),t.height=Math.floor(w*I),this.setViewport(0,0,c,w)},this.getCurrentViewport=function(c){return c.copy(C)},this.getViewport=function(c){return c.copy(Ue)},this.setViewport=function(c,w,I,O){c.isVector4?Ue.set(c.x,c.y,c.z,c.w):Ue.set(c,w,I,O),ue.viewport(C.copy(Ue).multiplyScalar(V).round())},this.getScissor=function(c){return c.copy(He)},this.setScissor=function(c,w,I,O){c.isVector4?He.set(c.x,c.y,c.z,c.w):He.set(c,w,I,O),ue.scissor(F.copy(He).multiplyScalar(V).round())},this.getScissorTest=function(){return nt},this.setScissorTest=function(c){ue.setScissorTest(nt=c)},this.setOpaqueSort=function(c){ge=c},this.setTransparentSort=function(c){Te=c},this.getClearColor=function(c){return c.copy(me.getClearColor())},this.setClearColor=function(){me.setClearColor(...arguments)},this.getClearAlpha=function(){return me.getClearAlpha()},this.setClearAlpha=function(){me.setClearAlpha(...arguments)},this.clear=function(c=!0,w=!0,I=!0){let O=0;if(c){let L=!1;if(H!==null){const $=H.texture.format;L=$===Jr||$===Qr||$===$r}if(L){const $=H.texture.type,ae=$===Yt||$===hn||$===Ln||$===pn||$===Yr||$===Kr,fe=me.getClearColor(),se=me.getClearAlpha(),xe=fe.r,be=fe.g,Ee=fe.b;ae?(N[0]=xe,N[1]=be,N[2]=Ee,N[3]=se,g.clearBufferuiv(g.COLOR,0,N)):(U[0]=xe,U[1]=be,U[2]=Ee,U[3]=se,g.clearBufferiv(g.COLOR,0,U))}else O|=g.COLOR_BUFFER_BIT}w&&(O|=g.DEPTH_BUFFER_BIT),I&&(O|=g.STENCIL_BUFFER_BIT,this.state.buffers.stencil.setMask(4294967295)),g.clear(O)},this.clearColor=function(){this.clear(!0,!1,!1)},this.clearDepth=function(){this.clear(!1,!0,!1)},this.clearStencil=function(){this.clear(!1,!1,!0)},this.dispose=function(){t.removeEventListener("webglcontextlost",te,!1),t.removeEventListener("webglcontextrestored",le,!1),t.removeEventListener("webglcontextcreationerror",j,!1),me.dispose(),B.dispose(),ve.dispose(),pe.dispose(),ct.dispose(),it.dispose(),y.dispose(),re.dispose(),Le.dispose(),G.dispose(),J.dispose(),J.removeEventListener("sessionstart",Rt),J.removeEventListener("sessionend",Si),Ft.stop()};function te(c){c.preventDefault(),console.log("THREE.WebGLRenderer: Context Lost."),D=!0}function le(){console.log("THREE.WebGLRenderer: Context Restored."),D=!1;const c=$e.autoReset,w=he.enabled,I=he.autoUpdate,O=he.needsUpdate,L=he.type;R(),$e.autoReset=c,he.enabled=w,he.autoUpdate=I,he.needsUpdate=O,he.type=L}function j(c){console.error("THREE.WebGLRenderer: A WebGL context could not be created. Reason: ",c.statusMessage)}function k(c){const w=c.target;w.removeEventListener("dispose",k),de(w)}function de(c){we(c),pe.remove(c)}function we(c){const w=pe.get(c).programs;w!==void 0&&(w.forEach(function(I){G.releaseProgram(I)}),c.isShaderMaterial&&G.releaseShaderCache(c))}this.renderBufferDirect=function(c,w,I,O,L,$){w===null&&(w=Se);const ae=L.isMesh&&L.matrixWorld.determinant()<0,fe=ma(c,w,I,O,L);ue.setMaterial(O,ae);let se=I.index,xe=1;if(O.wireframe===!0){if(se=l.getWireframeAttribute(I),se===void 0)return;xe=2}const be=I.drawRange,Ee=I.attributes.position;let Ne=be.start*xe,Ve=(be.start+be.count)*xe;$!==null&&(Ne=Math.max(Ne,$.start*xe),Ve=Math.min(Ve,($.start+$.count)*xe)),se!==null?(Ne=Math.max(Ne,0),Ve=Math.min(Ve,se.count)):Ee!=null&&(Ne=Math.max(Ne,0),Ve=Math.min(Ve,Ee.count));const tt=Ve-Ne;if(tt<0||tt===1/0)return;re.setup(L,O,fe,I,se);let Ke,We=oe;if(se!==null&&(Ke=h.get(se),We=Ae,We.setIndex(Ke)),L.isMesh)O.wireframe===!0?(ue.setLineWidth(O.wireframeLinewidth*pt()),We.setMode(g.LINES)):We.setMode(g.TRIANGLES);else if(L.isLine){let Me=O.linewidth;Me===void 0&&(Me=1),ue.setLineWidth(Me*pt()),L.isLineSegments?We.setMode(g.LINES):L.isLineLoop?We.setMode(g.LINE_LOOP):We.setMode(g.LINE_STRIP)}else L.isPoints?We.setMode(g.POINTS):L.isSprite&&We.setMode(g.TRIANGLES);if(L.isBatchedMesh)if(L._multiDrawInstances!==null)ni("THREE.WebGLRenderer: renderMultiDrawInstances has been deprecated and will be removed in r184. Append to renderMultiDraw arguments and use indirection."),We.renderMultiDrawInstances(L._multiDrawStarts,L._multiDrawCounts,L._multiDrawCount,L._multiDrawInstances);else if(De.get("WEBGL_multi_draw"))We.renderMultiDraw(L._multiDrawStarts,L._multiDrawCounts,L._multiDrawCount);else{const Me=L._multiDrawStarts,Qe=L._multiDrawCounts,Fe=L._multiDrawCount,Et=se?h.get(se).bytesPerElement:1,Kt=pe.get(O).currentProgram.getUniforms();for(let Mt=0;Mt<Fe;Mt++)Kt.setValue(g,"_gl_DrawID",Mt),We.render(Me[Mt]/Et,Qe[Mt])}else if(L.isInstancedMesh)We.renderInstances(Ne,tt,L.count);else if(I.isInstancedBufferGeometry){const Me=I._maxInstanceCount!==void 0?I._maxInstanceCount:1/0,Qe=Math.min(I.instanceCount,Me);We.renderInstances(Ne,tt,Qe)}else We.render(Ne,tt)};function Xe(c,w,I){c.transparent===!0&&c.side===Ut&&c.forceSinglePass===!1?(c.side=At,c.needsUpdate=!0,gn(c,w,I),c.side=un,c.needsUpdate=!0,gn(c,w,I),c.side=Ut):gn(c,w,I)}this.compile=function(c,w,I=null){I===null&&(I=c),r=ve.get(I),r.init(w),_.push(r),I.traverseVisible(function(L){L.isLight&&L.layers.test(w.layers)&&(r.pushLight(L),L.castShadow&&r.pushShadow(L))}),c!==I&&c.traverseVisible(function(L){L.isLight&&L.layers.test(w.layers)&&(r.pushLight(L),L.castShadow&&r.pushShadow(L))}),r.setupLights();const O=new Set;return c.traverse(function(L){if(!(L.isMesh||L.isPoints||L.isLine||L.isSprite))return;const $=L.material;if($)if(Array.isArray($))for(let ae=0;ae<$.length;ae++){const fe=$[ae];Xe(fe,I,L),O.add(fe)}else Xe($,I,L),O.add($)}),r=_.pop(),O},this.compileAsync=function(c,w,I=null){const O=this.compile(c,w,I);return new Promise(L=>{function $(){if(O.forEach(function(ae){pe.get(ae).currentProgram.isReady()&&O.delete(ae)}),O.size===0){L(c);return}setTimeout($,10)}De.get("KHR_parallel_shader_compile")!==null?$():setTimeout($,10)})};let Ge=null;function wt(c){Ge&&Ge(c)}function Rt(){Ft.stop()}function Si(){Ft.start()}const Ft=new sa;Ft.setAnimationLoop(wt),typeof self<"u"&&Ft.setContext(self),this.setAnimationLoop=function(c){Ge=c,J.setAnimationLoop(c),c===null?Ft.stop():Ft.start()},J.addEventListener("sessionstart",Rt),J.addEventListener("sessionend",Si),this.render=function(c,w){if(w!==void 0&&w.isCamera!==!0){console.error("THREE.WebGLRenderer.render: camera is not an instance of THREE.Camera.");return}if(D===!0)return;if(c.matrixWorldAutoUpdate===!0&&c.updateMatrixWorld(),w.parent===null&&w.matrixWorldAutoUpdate===!0&&w.updateMatrixWorld(),J.enabled===!0&&J.isPresenting===!0&&(J.cameraAutoUpdate===!0&&J.updateCamera(w),w=J.getCamera()),c.isScene===!0&&c.onBeforeRender(m,c,w,H),r=ve.get(c,_.length),r.init(w),_.push(r),q.multiplyMatrices(w.projectionMatrix,w.matrixWorldInverse),et.setFromProjectionMatrix(q,Ri,w.reversedDepth),z=this.localClippingEnabled,ke=ee.init(this.clippingPlanes,z),s=B.get(c,S.length),s.init(),S.push(s),J.enabled===!0&&J.isPresenting===!0){const $=m.xr.getDepthSensingMesh();$!==null&&Fn($,w,-1/0,m.sortObjects)}Fn(c,w,0,m.sortObjects),s.finish(),m.sortObjects===!0&&s.sort(ge,Te),Oe=J.enabled===!1||J.isPresenting===!1||J.hasDepthSensing()===!1,Oe&&me.addToRenderList(s,c),this.info.render.frame++,ke===!0&&ee.beginShadows();const I=r.state.shadowsArray;he.render(I,c,w),ke===!0&&ee.endShadows(),this.info.autoReset===!0&&this.info.reset();const O=s.opaque,L=s.transmissive;if(r.setupLights(),w.isArrayCamera){const $=w.cameras;if(L.length>0)for(let ae=0,fe=$.length;ae<fe;ae++){const se=$[ae];Mi(O,L,c,se)}Oe&&me.render(c);for(let ae=0,fe=$.length;ae<fe;ae++){const se=$[ae];Ei(s,c,se,se.viewport)}}else L.length>0&&Mi(O,L,c,w),Oe&&me.render(c),Ei(s,c,w);H!==null&&P===0&&(ye.updateMultisampleRenderTarget(H),ye.updateRenderTargetMipmap(H)),c.isScene===!0&&c.onAfterRender(m,c,w),re.resetDefaultState(),p=-1,u=null,_.pop(),_.length>0?(r=_[_.length-1],ke===!0&&ee.setGlobalState(m.clippingPlanes,r.state.camera)):r=null,S.pop(),S.length>0?s=S[S.length-1]:s=null};function Fn(c,w,I,O){if(c.visible===!1)return;if(c.layers.test(w.layers)){if(c.isGroup)I=c.renderOrder;else if(c.isLOD)c.autoUpdate===!0&&c.update(w);else if(c.isLight)r.pushLight(c),c.castShadow&&r.pushShadow(c);else if(c.isSprite){if(!c.frustumCulled||et.intersectsSprite(c)){O&&Pe.setFromMatrixPosition(c.matrixWorld).applyMatrix4(q);const ae=y.update(c),fe=c.material;fe.visible&&s.push(c,ae,fe,I,Pe.z,null)}}else if((c.isMesh||c.isLine||c.isPoints)&&(!c.frustumCulled||et.intersectsObject(c))){const ae=y.update(c),fe=c.material;if(O&&(c.boundingSphere!==void 0?(c.boundingSphere===null&&c.computeBoundingSphere(),Pe.copy(c.boundingSphere.center)):(ae.boundingSphere===null&&ae.computeBoundingSphere(),Pe.copy(ae.boundingSphere.center)),Pe.applyMatrix4(c.matrixWorld).applyMatrix4(q)),Array.isArray(fe)){const se=ae.groups;for(let xe=0,be=se.length;xe<be;xe++){const Ee=se[xe],Ne=fe[Ee.materialIndex];Ne&&Ne.visible&&s.push(c,ae,Ne,I,Pe.z,Ee)}}else fe.visible&&s.push(c,ae,fe,I,Pe.z,null)}}const $=c.children;for(let ae=0,fe=$.length;ae<fe;ae++)Fn($[ae],w,I,O)}function Ei(c,w,I,O){const L=c.opaque,$=c.transmissive,ae=c.transparent;r.setupLightsView(I),ke===!0&&ee.setGlobalState(m.clippingPlanes,I),O&&ue.viewport(C.copy(O)),L.length>0&&_n(L,w,I),$.length>0&&_n($,w,I),ae.length>0&&_n(ae,w,I),ue.buffers.depth.setTest(!0),ue.buffers.depth.setMask(!0),ue.buffers.color.setMask(!0),ue.setPolygonOffset(!1)}function Mi(c,w,I,O){if((I.isScene===!0?I.overrideMaterial:null)!==null)return;r.state.transmissionRenderTarget[O.id]===void 0&&(r.state.transmissionRenderTarget[O.id]=new nn(1,1,{generateMipmaps:!0,type:De.has("EXT_color_buffer_half_float")||De.has("EXT_color_buffer_float")?Un:Yt,minFilter:ln,samples:4,stencilBuffer:o,resolveDepthBuffer:!1,resolveStencilBuffer:!1,colorSpace:rt.workingColorSpace}));const $=r.state.transmissionRenderTarget[O.id],ae=O.viewport||C;$.setSize(ae.z*m.transmissionResolutionScale,ae.w*m.transmissionResolutionScale);const fe=m.getRenderTarget(),se=m.getActiveCubeFace(),xe=m.getActiveMipmapLevel();m.setRenderTarget($),m.getClearColor(Y),Z=m.getClearAlpha(),Z<1&&m.setClearColor(16777215,.5),m.clear(),Oe&&me.render(I);const be=m.toneMapping;m.toneMapping=Nt;const Ee=O.viewport;if(O.viewport!==void 0&&(O.viewport=void 0),r.setupLightsView(O),ke===!0&&ee.setGlobalState(m.clippingPlanes,O),_n(c,I,O),ye.updateMultisampleRenderTarget($),ye.updateRenderTargetMipmap($),De.has("WEBGL_multisampled_render_to_texture")===!1){let Ne=!1;for(let Ve=0,tt=w.length;Ve<tt;Ve++){const Ke=w[Ve],We=Ke.object,Me=Ke.geometry,Qe=Ke.material,Fe=Ke.group;if(Qe.side===Ut&&We.layers.test(O.layers)){const Et=Qe.side;Qe.side=At,Qe.needsUpdate=!0,Ti(We,I,O,Me,Qe,Fe),Qe.side=Et,Qe.needsUpdate=!0,Ne=!0}}Ne===!0&&(ye.updateMultisampleRenderTarget($),ye.updateRenderTargetMipmap($))}m.setRenderTarget(fe,se,xe),m.setClearColor(Y,Z),Ee!==void 0&&(O.viewport=Ee),m.toneMapping=be}function _n(c,w,I){const O=w.isScene===!0?w.overrideMaterial:null;for(let L=0,$=c.length;L<$;L++){const ae=c[L],fe=ae.object,se=ae.geometry,xe=ae.group;let be=ae.material;be.allowOverride===!0&&O!==null&&(be=O),fe.layers.test(I.layers)&&Ti(fe,w,I,se,be,xe)}}function Ti(c,w,I,O,L,$){c.onBeforeRender(m,w,I,O,L,$),c.modelViewMatrix.multiplyMatrices(I.matrixWorldInverse,c.matrixWorld),c.normalMatrix.getNormalMatrix(c.modelViewMatrix),L.onBeforeRender(m,w,I,O,c,$),L.transparent===!0&&L.side===Ut&&L.forceSinglePass===!1?(L.side=At,L.needsUpdate=!0,m.renderBufferDirect(I,w,O,L,c,$),L.side=un,L.needsUpdate=!0,m.renderBufferDirect(I,w,O,L,c,$),L.side=Ut):m.renderBufferDirect(I,w,O,L,c,$),c.onAfterRender(m,w,I,O,L,$)}function gn(c,w,I){w.isScene!==!0&&(w=Se);const O=pe.get(c),L=r.state.lights,$=r.state.shadowsArray,ae=L.state.version,fe=G.getParameters(c,L.state,$,w,I),se=G.getProgramCacheKey(fe);let xe=O.programs;O.environment=c.isMeshStandardMaterial?w.environment:null,O.fog=w.fog,O.envMap=(c.isMeshStandardMaterial?it:ct).get(c.envMap||O.environment),O.envMapRotation=O.environment!==null&&c.envMap===null?w.environmentRotation:c.envMapRotation,xe===void 0&&(c.addEventListener("dispose",k),xe=new Map,O.programs=xe);let be=xe.get(se);if(be!==void 0){if(O.currentProgram===be&&O.lightsStateVersion===ae)return Ai(c,fe),be}else fe.uniforms=G.getUniforms(c),c.onBeforeCompile(fe,m),be=G.acquireProgram(fe,se),xe.set(se,be),O.uniforms=fe.uniforms;const Ee=O.uniforms;return(!c.isShaderMaterial&&!c.isRawShaderMaterial||c.clipping===!0)&&(Ee.clippingPlanes=ee.uniform),Ai(c,fe),O.needsLights=ga(c),O.lightsStateVersion=ae,O.needsLights&&(Ee.ambientLightColor.value=L.state.ambient,Ee.lightProbe.value=L.state.probe,Ee.directionalLights.value=L.state.directional,Ee.directionalLightShadows.value=L.state.directionalShadow,Ee.spotLights.value=L.state.spot,Ee.spotLightShadows.value=L.state.spotShadow,Ee.rectAreaLights.value=L.state.rectArea,Ee.ltc_1.value=L.state.rectAreaLTC1,Ee.ltc_2.value=L.state.rectAreaLTC2,Ee.pointLights.value=L.state.point,Ee.pointLightShadows.value=L.state.pointShadow,Ee.hemisphereLights.value=L.state.hemi,Ee.directionalShadowMap.value=L.state.directionalShadowMap,Ee.directionalShadowMatrix.value=L.state.directionalShadowMatrix,Ee.spotShadowMap.value=L.state.spotShadowMap,Ee.spotLightMatrix.value=L.state.spotLightMatrix,Ee.spotLightMap.value=L.state.spotLightMap,Ee.pointShadowMap.value=L.state.pointShadowMap,Ee.pointShadowMatrix.value=L.state.pointShadowMatrix),O.currentProgram=be,O.uniformsList=null,be}function xi(c){if(c.uniformsList===null){const w=c.currentProgram.getUniforms();c.uniformsList=Pn.seqWithValue(w.seq,c.uniforms)}return c.uniformsList}function Ai(c,w){const I=pe.get(c);I.outputColorSpace=w.outputColorSpace,I.batching=w.batching,I.batchingColor=w.batchingColor,I.instancing=w.instancing,I.instancingColor=w.instancingColor,I.instancingMorph=w.instancingMorph,I.skinning=w.skinning,I.morphTargets=w.morphTargets,I.morphNormals=w.morphNormals,I.morphColors=w.morphColors,I.morphTargetsCount=w.morphTargetsCount,I.numClippingPlanes=w.numClippingPlanes,I.numIntersection=w.numClipIntersection,I.vertexAlphas=w.vertexAlphas,I.vertexTangents=w.vertexTangents,I.toneMapping=w.toneMapping}function ma(c,w,I,O,L){w.isScene!==!0&&(w=Se),ye.resetTextureUnits();const $=w.fog,ae=O.isMeshStandardMaterial?w.environment:null,fe=H===null?m.outputColorSpace:H.isXRRenderTarget===!0?H.texture.colorSpace:yn,se=(O.isMeshStandardMaterial?it:ct).get(O.envMap||ae),xe=O.vertexColors===!0&&!!I.attributes.color&&I.attributes.color.itemSize===4,be=!!I.attributes.tangent&&(!!O.normalMap||O.anisotropy>0),Ee=!!I.morphAttributes.position,Ne=!!I.morphAttributes.normal,Ve=!!I.morphAttributes.color;let tt=Nt;O.toneMapped&&(H===null||H.isXRRenderTarget===!0)&&(tt=m.toneMapping);const Ke=I.morphAttributes.position||I.morphAttributes.normal||I.morphAttributes.color,We=Ke!==void 0?Ke.length:0,Me=pe.get(O),Qe=r.state.lights;if(ke===!0&&(z===!0||c!==u)){const ht=c===u&&O.id===p;ee.setState(O,c,ht)}let Fe=!1;O.version===Me.__version?(Me.needsLights&&Me.lightsStateVersion!==Qe.state.version||Me.outputColorSpace!==fe||L.isBatchedMesh&&Me.batching===!1||!L.isBatchedMesh&&Me.batching===!0||L.isBatchedMesh&&Me.batchingColor===!0&&L.colorTexture===null||L.isBatchedMesh&&Me.batchingColor===!1&&L.colorTexture!==null||L.isInstancedMesh&&Me.instancing===!1||!L.isInstancedMesh&&Me.instancing===!0||L.isSkinnedMesh&&Me.skinning===!1||!L.isSkinnedMesh&&Me.skinning===!0||L.isInstancedMesh&&Me.instancingColor===!0&&L.instanceColor===null||L.isInstancedMesh&&Me.instancingColor===!1&&L.instanceColor!==null||L.isInstancedMesh&&Me.instancingMorph===!0&&L.morphTexture===null||L.isInstancedMesh&&Me.instancingMorph===!1&&L.morphTexture!==null||Me.envMap!==se||O.fog===!0&&Me.fog!==$||Me.numClippingPlanes!==void 0&&(Me.numClippingPlanes!==ee.numPlanes||Me.numIntersection!==ee.numIntersection)||Me.vertexAlphas!==xe||Me.vertexTangents!==be||Me.morphTargets!==Ee||Me.morphNormals!==Ne||Me.morphColors!==Ve||Me.toneMapping!==tt||Me.morphTargetsCount!==We)&&(Fe=!0):(Fe=!0,Me.__version=O.version);let Et=Me.currentProgram;Fe===!0&&(Et=gn(O,w,L));let Kt=!1,Mt=!1,on=!1;const Je=Et.getUniforms(),Tt=Me.uniforms;if(ue.useProgram(Et.program)&&(Kt=!0,Mt=!0,on=!0),O.id!==p&&(p=O.id,Mt=!0),Kt||u!==c){ue.buffers.depth.getReversed()&&c.reversedDepth!==!0&&(c._reversedDepth=!0,c.updateProjectionMatrix()),Je.setValue(g,"projectionMatrix",c.projectionMatrix),Je.setValue(g,"viewMatrix",c.matrixWorldInverse);const mt=Je.map.cameraPosition;mt!==void 0&&mt.setValue(g,ce.setFromMatrixPosition(c.matrixWorld)),Re.logarithmicDepthBuffer&&Je.setValue(g,"logDepthBufFC",2/(Math.log(c.far+1)/Math.LN2)),(O.isMeshPhongMaterial||O.isMeshToonMaterial||O.isMeshLambertMaterial||O.isMeshBasicMaterial||O.isMeshStandardMaterial||O.isShaderMaterial)&&Je.setValue(g,"isOrthographic",c.isOrthographicCamera===!0),u!==c&&(u=c,Mt=!0,on=!0)}if(L.isSkinnedMesh){Je.setOptional(g,L,"bindMatrix"),Je.setOptional(g,L,"bindMatrixInverse");const ht=L.skeleton;ht&&(ht.boneTexture===null&&ht.computeBoneTexture(),Je.setValue(g,"boneTexture",ht.boneTexture,ye))}L.isBatchedMesh&&(Je.setOptional(g,L,"batchingTexture"),Je.setValue(g,"batchingTexture",L._matricesTexture,ye),Je.setOptional(g,L,"batchingIdTexture"),Je.setValue(g,"batchingIdTexture",L._indirectTexture,ye),Je.setOptional(g,L,"batchingColorTexture"),L._colorsTexture!==null&&Je.setValue(g,"batchingColorTexture",L._colorsTexture,ye));const xt=I.morphAttributes;if((xt.position!==void 0||xt.normal!==void 0||xt.color!==void 0)&&Q.update(L,I,Et),(Mt||Me.receiveShadow!==L.receiveShadow)&&(Me.receiveShadow=L.receiveShadow,Je.setValue(g,"receiveShadow",L.receiveShadow)),O.isMeshGouraudMaterial&&O.envMap!==null&&(Tt.envMap.value=se,Tt.flipEnvMap.value=se.isCubeTexture&&se.isRenderTargetTexture===!1?-1:1),O.isMeshStandardMaterial&&O.envMap===null&&w.environment!==null&&(Tt.envMapIntensity.value=w.environmentIntensity),Mt&&(Je.setValue(g,"toneMappingExposure",m.toneMappingExposure),Me.needsLights&&_a(Tt,on),$&&O.fog===!0&&K.refreshFogUniforms(Tt,$),K.refreshMaterialUniforms(Tt,O,V,ie,r.state.transmissionRenderTarget[c.id]),Pn.upload(g,xi(Me),Tt,ye)),O.isShaderMaterial&&O.uniformsNeedUpdate===!0&&(Pn.upload(g,xi(Me),Tt,ye),O.uniformsNeedUpdate=!1),O.isSpriteMaterial&&Je.setValue(g,"center",L.center),Je.setValue(g,"modelViewMatrix",L.modelViewMatrix),Je.setValue(g,"normalMatrix",L.normalMatrix),Je.setValue(g,"modelMatrix",L.matrixWorld),O.isShaderMaterial||O.isRawShaderMaterial){const ht=O.uniformsGroups;for(let mt=0,Bn=ht.length;mt<Bn;mt++){const Bt=ht[mt];Le.update(Bt,Et),Le.bind(Bt,Et)}}return Et}function _a(c,w){c.ambientLightColor.needsUpdate=w,c.lightProbe.needsUpdate=w,c.directionalLights.needsUpdate=w,c.directionalLightShadows.needsUpdate=w,c.pointLights.needsUpdate=w,c.pointLightShadows.needsUpdate=w,c.spotLights.needsUpdate=w,c.spotLightShadows.needsUpdate=w,c.rectAreaLights.needsUpdate=w,c.hemisphereLights.needsUpdate=w}function ga(c){return c.isMeshLambertMaterial||c.isMeshToonMaterial||c.isMeshPhongMaterial||c.isMeshStandardMaterial||c.isShadowMaterial||c.isShaderMaterial&&c.lights===!0}this.getActiveCubeFace=function(){return A},this.getActiveMipmapLevel=function(){return P},this.getRenderTarget=function(){return H},this.setRenderTargetTextures=function(c,w,I){const O=pe.get(c);O.__autoAllocateDepthBuffer=c.resolveDepthBuffer===!1,O.__autoAllocateDepthBuffer===!1&&(O.__useRenderToTexture=!1),pe.get(c.texture).__webglTexture=w,pe.get(c.depthTexture).__webglTexture=O.__autoAllocateDepthBuffer?void 0:I,O.__hasExternalTextures=!0},this.setRenderTargetFramebuffer=function(c,w){const I=pe.get(c);I.__webglFramebuffer=w,I.__useDefaultFramebuffer=w===void 0};const va=g.createFramebuffer();this.setRenderTarget=function(c,w=0,I=0){H=c,A=w,P=I;let O=!0,L=null,$=!1,ae=!1;if(c){const se=pe.get(c);if(se.__useDefaultFramebuffer!==void 0)ue.bindFramebuffer(g.FRAMEBUFFER,null),O=!1;else if(se.__webglFramebuffer===void 0)ye.setupRenderTarget(c);else if(se.__hasExternalTextures)ye.rebindTextures(c,pe.get(c.texture).__webglTexture,pe.get(c.depthTexture).__webglTexture);else if(c.depthBuffer){const Ee=c.depthTexture;if(se.__boundDepthTexture!==Ee){if(Ee!==null&&pe.has(Ee)&&(c.width!==Ee.image.width||c.height!==Ee.image.height))throw new Error("WebGLRenderTarget: Attached DepthTexture is initialized to the incorrect size.");ye.setupDepthRenderbuffer(c)}}const xe=c.texture;(xe.isData3DTexture||xe.isDataArrayTexture||xe.isCompressedArrayTexture)&&(ae=!0);const be=pe.get(c).__webglFramebuffer;c.isWebGLCubeRenderTarget?(Array.isArray(be[w])?L=be[w][I]:L=be[w],$=!0):c.samples>0&&ye.useMultisampledRTT(c)===!1?L=pe.get(c).__webglMultisampledFramebuffer:Array.isArray(be)?L=be[I]:L=be,C.copy(c.viewport),F.copy(c.scissor),X=c.scissorTest}else C.copy(Ue).multiplyScalar(V).floor(),F.copy(He).multiplyScalar(V).floor(),X=nt;if(I!==0&&(L=va),ue.bindFramebuffer(g.FRAMEBUFFER,L)&&O&&ue.drawBuffers(c,L),ue.viewport(C),ue.scissor(F),ue.setScissorTest(X),$){const se=pe.get(c.texture);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_CUBE_MAP_POSITIVE_X+w,se.__webglTexture,I)}else if(ae){const se=w;for(let xe=0;xe<c.textures.length;xe++){const be=pe.get(c.textures[xe]);g.framebufferTextureLayer(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0+xe,be.__webglTexture,I,se)}}else if(c!==null&&I!==0){const se=pe.get(c.texture);g.framebufferTexture2D(g.FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,se.__webglTexture,I)}p=-1},this.readRenderTargetPixels=function(c,w,I,O,L,$,ae,fe=0){if(!(c&&c.isWebGLRenderTarget)){console.error("THREE.WebGLRenderer.readRenderTargetPixels: renderTarget is not THREE.WebGLRenderTarget.");return}let se=pe.get(c).__webglFramebuffer;if(c.isWebGLCubeRenderTarget&&ae!==void 0&&(se=se[ae]),se){ue.bindFramebuffer(g.FRAMEBUFFER,se);try{const xe=c.textures[fe],be=xe.format,Ee=xe.type;if(!Re.textureFormatReadable(be)){console.error("THREE.WebGLRenderer.readRenderTargetPixels: renderTarget is not in RGBA or implementation defined format.");return}if(!Re.textureTypeReadable(Ee)){console.error("THREE.WebGLRenderer.readRenderTargetPixels: renderTarget is not in UnsignedByteType or implementation defined type.");return}w>=0&&w<=c.width-O&&I>=0&&I<=c.height-L&&(c.textures.length>1&&g.readBuffer(g.COLOR_ATTACHMENT0+fe),g.readPixels(w,I,O,L,_e.convert(be),_e.convert(Ee),$))}finally{const xe=H!==null?pe.get(H).__webglFramebuffer:null;ue.bindFramebuffer(g.FRAMEBUFFER,xe)}}},this.readRenderTargetPixelsAsync=async function(c,w,I,O,L,$,ae,fe=0){if(!(c&&c.isWebGLRenderTarget))throw new Error("THREE.WebGLRenderer.readRenderTargetPixels: renderTarget is not THREE.WebGLRenderTarget.");let se=pe.get(c).__webglFramebuffer;if(c.isWebGLCubeRenderTarget&&ae!==void 0&&(se=se[ae]),se)if(w>=0&&w<=c.width-O&&I>=0&&I<=c.height-L){ue.bindFramebuffer(g.FRAMEBUFFER,se);const xe=c.textures[fe],be=xe.format,Ee=xe.type;if(!Re.textureFormatReadable(be))throw new Error("THREE.WebGLRenderer.readRenderTargetPixelsAsync: renderTarget is not in RGBA or implementation defined format.");if(!Re.textureTypeReadable(Ee))throw new Error("THREE.WebGLRenderer.readRenderTargetPixelsAsync: renderTarget is not in UnsignedByteType or implementation defined type.");const Ne=g.createBuffer();g.bindBuffer(g.PIXEL_PACK_BUFFER,Ne),g.bufferData(g.PIXEL_PACK_BUFFER,$.byteLength,g.STREAM_READ),c.textures.length>1&&g.readBuffer(g.COLOR_ATTACHMENT0+fe),g.readPixels(w,I,O,L,_e.convert(be),_e.convert(Ee),0);const Ve=H!==null?pe.get(H).__webglFramebuffer:null;ue.bindFramebuffer(g.FRAMEBUFFER,Ve);const tt=g.fenceSync(g.SYNC_GPU_COMMANDS_COMPLETE,0);return g.flush(),await xa(g,tt,4),g.bindBuffer(g.PIXEL_PACK_BUFFER,Ne),g.getBufferSubData(g.PIXEL_PACK_BUFFER,0,$),g.deleteBuffer(Ne),g.deleteSync(tt),$}else throw new Error("THREE.WebGLRenderer.readRenderTargetPixelsAsync: requested read bounds are out of range.")},this.copyFramebufferToTexture=function(c,w=null,I=0){const O=Math.pow(2,-I),L=Math.floor(c.image.width*O),$=Math.floor(c.image.height*O),ae=w!==null?w.x:0,fe=w!==null?w.y:0;ye.setTexture2D(c,0),g.copyTexSubImage2D(g.TEXTURE_2D,I,0,0,ae,fe,L,$),ue.unbindTexture()};const Sa=g.createFramebuffer(),Ea=g.createFramebuffer();this.copyTextureToTexture=function(c,w,I=null,O=null,L=0,$=null){$===null&&(L!==0?(ni("WebGLRenderer: copyTextureToTexture function signature has changed to support src and dst mipmap levels."),$=L,L=0):$=0);let ae,fe,se,xe,be,Ee,Ne,Ve,tt;const Ke=c.isCompressedTexture?c.mipmaps[$]:c.image;if(I!==null)ae=I.max.x-I.min.x,fe=I.max.y-I.min.y,se=I.isBox3?I.max.z-I.min.z:1,xe=I.min.x,be=I.min.y,Ee=I.isBox3?I.min.z:0;else{const xt=Math.pow(2,-L);ae=Math.floor(Ke.width*xt),fe=Math.floor(Ke.height*xt),c.isDataArrayTexture?se=Ke.depth:c.isData3DTexture?se=Math.floor(Ke.depth*xt):se=1,xe=0,be=0,Ee=0}O!==null?(Ne=O.x,Ve=O.y,tt=O.z):(Ne=0,Ve=0,tt=0);const We=_e.convert(w.format),Me=_e.convert(w.type);let Qe;w.isData3DTexture?(ye.setTexture3D(w,0),Qe=g.TEXTURE_3D):w.isDataArrayTexture||w.isCompressedArrayTexture?(ye.setTexture2DArray(w,0),Qe=g.TEXTURE_2D_ARRAY):(ye.setTexture2D(w,0),Qe=g.TEXTURE_2D),g.pixelStorei(g.UNPACK_FLIP_Y_WEBGL,w.flipY),g.pixelStorei(g.UNPACK_PREMULTIPLY_ALPHA_WEBGL,w.premultiplyAlpha),g.pixelStorei(g.UNPACK_ALIGNMENT,w.unpackAlignment);const Fe=g.getParameter(g.UNPACK_ROW_LENGTH),Et=g.getParameter(g.UNPACK_IMAGE_HEIGHT),Kt=g.getParameter(g.UNPACK_SKIP_PIXELS),Mt=g.getParameter(g.UNPACK_SKIP_ROWS),on=g.getParameter(g.UNPACK_SKIP_IMAGES);g.pixelStorei(g.UNPACK_ROW_LENGTH,Ke.width),g.pixelStorei(g.UNPACK_IMAGE_HEIGHT,Ke.height),g.pixelStorei(g.UNPACK_SKIP_PIXELS,xe),g.pixelStorei(g.UNPACK_SKIP_ROWS,be),g.pixelStorei(g.UNPACK_SKIP_IMAGES,Ee);const Je=c.isDataArrayTexture||c.isData3DTexture,Tt=w.isDataArrayTexture||w.isData3DTexture;if(c.isDepthTexture){const xt=pe.get(c),ht=pe.get(w),mt=pe.get(xt.__renderTarget),Bn=pe.get(ht.__renderTarget);ue.bindFramebuffer(g.READ_FRAMEBUFFER,mt.__webglFramebuffer),ue.bindFramebuffer(g.DRAW_FRAMEBUFFER,Bn.__webglFramebuffer);for(let Bt=0;Bt<se;Bt++)Je&&(g.framebufferTextureLayer(g.READ_FRAMEBUFFER,g.COLOR_ATTACHMENT0,pe.get(c).__webglTexture,L,Ee+Bt),g.framebufferTextureLayer(g.DRAW_FRAMEBUFFER,g.COLOR_ATTACHMENT0,pe.get(w).__webglTexture,$,tt+Bt)),g.blitFramebuffer(xe,be,ae,fe,Ne,Ve,ae,fe,g.DEPTH_BUFFER_BIT,g.NEAREST);ue.bindFramebuffer(g.READ_FRAMEBUFFER,null),ue.bindFramebuffer(g.DRAW_FRAMEBUFFER,null)}else if(L!==0||c.isRenderTargetTexture||pe.has(c)){const xt=pe.get(c),ht=pe.get(w);ue.bindFramebuffer(g.READ_FRAMEBUFFER,Sa),ue.bindFramebuffer(g.DRAW_FRAMEBUFFER,Ea);for(let mt=0;mt<se;mt++)Je?g.framebufferTextureLayer(g.READ_FRAMEBUFFER,g.COLOR_ATTACHMENT0,xt.__webglTexture,L,Ee+mt):g.framebufferTexture2D(g.READ_FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,xt.__webglTexture,L),Tt?g.framebufferTextureLayer(g.DRAW_FRAMEBUFFER,g.COLOR_ATTACHMENT0,ht.__webglTexture,$,tt+mt):g.framebufferTexture2D(g.DRAW_FRAMEBUFFER,g.COLOR_ATTACHMENT0,g.TEXTURE_2D,ht.__webglTexture,$),L!==0?g.blitFramebuffer(xe,be,ae,fe,Ne,Ve,ae,fe,g.COLOR_BUFFER_BIT,g.NEAREST):Tt?g.copyTexSubImage3D(Qe,$,Ne,Ve,tt+mt,xe,be,ae,fe):g.copyTexSubImage2D(Qe,$,Ne,Ve,xe,be,ae,fe);ue.bindFramebuffer(g.READ_FRAMEBUFFER,null),ue.bindFramebuffer(g.DRAW_FRAMEBUFFER,null)}else Tt?c.isDataTexture||c.isData3DTexture?g.texSubImage3D(Qe,$,Ne,Ve,tt,ae,fe,se,We,Me,Ke.data):w.isCompressedArrayTexture?g.compressedTexSubImage3D(Qe,$,Ne,Ve,tt,ae,fe,se,We,Ke.data):g.texSubImage3D(Qe,$,Ne,Ve,tt,ae,fe,se,We,Me,Ke):c.isDataTexture?g.texSubImage2D(g.TEXTURE_2D,$,Ne,Ve,ae,fe,We,Me,Ke.data):c.isCompressedTexture?g.compressedTexSubImage2D(g.TEXTURE_2D,$,Ne,Ve,Ke.width,Ke.height,We,Ke.data):g.texSubImage2D(g.TEXTURE_2D,$,Ne,Ve,ae,fe,We,Me,Ke);g.pixelStorei(g.UNPACK_ROW_LENGTH,Fe),g.pixelStorei(g.UNPACK_IMAGE_HEIGHT,Et),g.pixelStorei(g.UNPACK_SKIP_PIXELS,Kt),g.pixelStorei(g.UNPACK_SKIP_ROWS,Mt),g.pixelStorei(g.UNPACK_SKIP_IMAGES,on),$===0&&w.generateMipmaps&&g.generateMipmap(Qe),ue.unbindTexture()},this.initRenderTarget=function(c){pe.get(c).__webglFramebuffer===void 0&&ye.setupRenderTarget(c)},this.initTexture=function(c){c.isCubeTexture?ye.setTextureCube(c,0):c.isData3DTexture?ye.setTexture3D(c,0):c.isDataArrayTexture||c.isCompressedArrayTexture?ye.setTexture2DArray(c,0):ye.setTexture2D(c,0),ue.unbindTexture()},this.resetState=function(){A=0,P=0,H=null,ue.reset(),re.reset()},typeof __THREE_DEVTOOLS__<"u"&&__THREE_DEVTOOLS__.dispatchEvent(new CustomEvent("observe",{detail:this}))}get coordinateSystem(){return Ri}get outputColorSpace(){return this._outputColorSpace}set outputColorSpace(n){this._outputColorSpace=n;const t=this.getContext();t.drawingBufferColorSpace=rt._getDrawingBufferColorSpace(n),t.unpackColorSpace=rt._getUnpackColorSpace()}}const yr={type:"change"},vi={type:"start"},ua={type:"end"},Tn=new ko,Ir=new Wr,Ld=Math.cos(70*aa.DEG2RAD),at=new Ce,_t=2*Math.PI,ze={NONE:-1,ROTATE:0,DOLLY:1,PAN:2,TOUCH_ROTATE:3,TOUCH_PAN:4,TOUCH_DOLLY_PAN:5,TOUCH_DOLLY_ROTATE:6},$n=1e-6;class $d extends zo{constructor(n,t=null){super(n,t),this.state=ze.NONE,this.target=new Ce,this.cursor=new Ce,this.minDistance=0,this.maxDistance=1/0,this.minZoom=0,this.maxZoom=1/0,this.minTargetRadius=0,this.maxTargetRadius=1/0,this.minPolarAngle=0,this.maxPolarAngle=Math.PI,this.minAzimuthAngle=-1/0,this.maxAzimuthAngle=1/0,this.enableDamping=!1,this.dampingFactor=.05,this.enableZoom=!0,this.zoomSpeed=1,this.enableRotate=!0,this.rotateSpeed=1,this.keyRotateSpeed=1,this.enablePan=!0,this.panSpeed=1,this.screenSpacePanning=!0,this.keyPanSpeed=7,this.zoomToCursor=!1,this.autoRotate=!1,this.autoRotateSpeed=2,this.keys={LEFT:"ArrowLeft",UP:"ArrowUp",RIGHT:"ArrowRight",BOTTOM:"ArrowDown"},this.mouseButtons={LEFT:en.ROTATE,MIDDLE:en.DOLLY,RIGHT:en.PAN},this.touches={ONE:$t.ROTATE,TWO:$t.DOLLY_PAN},this.target0=this.target.clone(),this.position0=this.object.position.clone(),this.zoom0=this.object.zoom,this._domElementKeyEvents=null,this._lastPosition=new Ce,this._lastQuaternion=new sr,this._lastTargetPosition=new Ce,this._quat=new sr().setFromUnitVectors(n.up,new Ce(0,1,0)),this._quatInverse=this._quat.clone().invert(),this._spherical=new lr,this._sphericalDelta=new lr,this._scale=1,this._panOffset=new Ce,this._rotateStart=new Ye,this._rotateEnd=new Ye,this._rotateDelta=new Ye,this._panStart=new Ye,this._panEnd=new Ye,this._panDelta=new Ye,this._dollyStart=new Ye,this._dollyEnd=new Ye,this._dollyDelta=new Ye,this._dollyDirection=new Ce,this._mouse=new Ye,this._performCursorZoom=!1,this._pointers=[],this._pointerPositions={},this._controlActive=!1,this._onPointerMove=yd.bind(this),this._onPointerDown=Ud.bind(this),this._onPointerUp=Id.bind(this),this._onContextMenu=Vd.bind(this),this._onMouseWheel=Fd.bind(this),this._onKeyDown=Bd.bind(this),this._onTouchStart=Hd.bind(this),this._onTouchMove=Gd.bind(this),this._onMouseDown=Nd.bind(this),this._onMouseMove=Od.bind(this),this._interceptControlDown=zd.bind(this),this._interceptControlUp=kd.bind(this),this.domElement!==null&&this.connect(this.domElement),this.update()}connect(n){super.connect(n),this.domElement.addEventListener("pointerdown",this._onPointerDown),this.domElement.addEventListener("pointercancel",this._onPointerUp),this.domElement.addEventListener("contextmenu",this._onContextMenu),this.domElement.addEventListener("wheel",this._onMouseWheel,{passive:!1}),this.domElement.getRootNode().addEventListener("keydown",this._interceptControlDown,{passive:!0,capture:!0}),this.domElement.style.touchAction="none"}disconnect(){this.domElement.removeEventListener("pointerdown",this._onPointerDown),this.domElement.removeEventListener("pointermove",this._onPointerMove),this.domElement.removeEventListener("pointerup",this._onPointerUp),this.domElement.removeEventListener("pointercancel",this._onPointerUp),this.domElement.removeEventListener("wheel",this._onMouseWheel),this.domElement.removeEventListener("contextmenu",this._onContextMenu),this.stopListenToKeyEvents(),this.domElement.getRootNode().removeEventListener("keydown",this._interceptControlDown,{capture:!0}),this.domElement.style.touchAction="auto"}dispose(){this.disconnect()}getPolarAngle(){return this._spherical.phi}getAzimuthalAngle(){return this._spherical.theta}getDistance(){return this.object.position.distanceTo(this.target)}listenToKeyEvents(n){n.addEventListener("keydown",this._onKeyDown),this._domElementKeyEvents=n}stopListenToKeyEvents(){this._domElementKeyEvents!==null&&(this._domElementKeyEvents.removeEventListener("keydown",this._onKeyDown),this._domElementKeyEvents=null)}saveState(){this.target0.copy(this.target),this.position0.copy(this.object.position),this.zoom0=this.object.zoom}reset(){this.target.copy(this.target0),this.object.position.copy(this.position0),this.object.zoom=this.zoom0,this.object.updateProjectionMatrix(),this.dispatchEvent(yr),this.update(),this.state=ze.NONE}update(n=null){const t=this.object.position;at.copy(t).sub(this.target),at.applyQuaternion(this._quat),this._spherical.setFromVector3(at),this.autoRotate&&this.state===ze.NONE&&this._rotateLeft(this._getAutoRotationAngle(n)),this.enableDamping?(this._spherical.theta+=this._sphericalDelta.theta*this.dampingFactor,this._spherical.phi+=this._sphericalDelta.phi*this.dampingFactor):(this._spherical.theta+=this._sphericalDelta.theta,this._spherical.phi+=this._sphericalDelta.phi);let i=this.minAzimuthAngle,a=this.maxAzimuthAngle;isFinite(i)&&isFinite(a)&&(i<-Math.PI?i+=_t:i>Math.PI&&(i-=_t),a<-Math.PI?a+=_t:a>Math.PI&&(a-=_t),i<=a?this._spherical.theta=Math.max(i,Math.min(a,this._spherical.theta)):this._spherical.theta=this._spherical.theta>(i+a)/2?Math.max(i,this._spherical.theta):Math.min(a,this._spherical.theta)),this._spherical.phi=Math.max(this.minPolarAngle,Math.min(this.maxPolarAngle,this._spherical.phi)),this._spherical.makeSafe(),this.enableDamping===!0?this.target.addScaledVector(this._panOffset,this.dampingFactor):this.target.add(this._panOffset),this.target.sub(this.cursor),this.target.clampLength(this.minTargetRadius,this.maxTargetRadius),this.target.add(this.cursor);let o=!1;if(this.zoomToCursor&&this._performCursorZoom||this.object.isOrthographicCamera)this._spherical.radius=this._clampDistance(this._spherical.radius);else{const d=this._spherical.radius;this._spherical.radius=this._clampDistance(this._spherical.radius*this._scale),o=d!=this._spherical.radius}if(at.setFromSpherical(this._spherical),at.applyQuaternion(this._quatInverse),t.copy(this.target).add(at),this.object.lookAt(this.target),this.enableDamping===!0?(this._sphericalDelta.theta*=1-this.dampingFactor,this._sphericalDelta.phi*=1-this.dampingFactor,this._panOffset.multiplyScalar(1-this.dampingFactor)):(this._sphericalDelta.set(0,0,0),this._panOffset.set(0,0,0)),this.zoomToCursor&&this._performCursorZoom){let d=null;if(this.object.isPerspectiveCamera){const f=at.length();d=this._clampDistance(f*this._scale);const b=f-d;this.object.position.addScaledVector(this._dollyDirection,b),this.object.updateMatrixWorld(),o=!!b}else if(this.object.isOrthographicCamera){const f=new Ce(this._mouse.x,this._mouse.y,0);f.unproject(this.object);const b=this.object.zoom;this.object.zoom=Math.max(this.minZoom,Math.min(this.maxZoom,this.object.zoom/this._scale)),this.object.updateProjectionMatrix(),o=b!==this.object.zoom;const M=new Ce(this._mouse.x,this._mouse.y,0);M.unproject(this.object),this.object.position.sub(M).add(f),this.object.updateMatrixWorld(),d=at.length()}else console.warn("WARNING: OrbitControls.js encountered an unknown camera type - zoom to cursor disabled."),this.zoomToCursor=!1;d!==null&&(this.screenSpacePanning?this.target.set(0,0,-1).transformDirection(this.object.matrix).multiplyScalar(d).add(this.object.position):(Tn.origin.copy(this.object.position),Tn.direction.set(0,0,-1).transformDirection(this.object.matrix),Math.abs(this.object.up.dot(Tn.direction))<Ld?this.object.lookAt(this.target):(Ir.setFromNormalAndCoplanarPoint(this.object.up,this.target),Tn.intersectPlane(Ir,this.target))))}else if(this.object.isOrthographicCamera){const d=this.object.zoom;this.object.zoom=Math.max(this.minZoom,Math.min(this.maxZoom,this.object.zoom/this._scale)),d!==this.object.zoom&&(this.object.updateProjectionMatrix(),o=!0)}return this._scale=1,this._performCursorZoom=!1,o||this._lastPosition.distanceToSquared(this.object.position)>$n||8*(1-this._lastQuaternion.dot(this.object.quaternion))>$n||this._lastTargetPosition.distanceToSquared(this.target)>$n?(this.dispatchEvent(yr),this._lastPosition.copy(this.object.position),this._lastQuaternion.copy(this.object.quaternion),this._lastTargetPosition.copy(this.target),!0):!1}_getAutoRotationAngle(n){return n!==null?_t/60*this.autoRotateSpeed*n:_t/60/60*this.autoRotateSpeed}_getZoomScale(n){const t=Math.abs(n*.01);return Math.pow(.95,this.zoomSpeed*t)}_rotateLeft(n){this._sphericalDelta.theta-=n}_rotateUp(n){this._sphericalDelta.phi-=n}_panLeft(n,t){at.setFromMatrixColumn(t,0),at.multiplyScalar(-n),this._panOffset.add(at)}_panUp(n,t){this.screenSpacePanning===!0?at.setFromMatrixColumn(t,1):(at.setFromMatrixColumn(t,0),at.crossVectors(this.object.up,at)),at.multiplyScalar(n),this._panOffset.add(at)}_pan(n,t){const i=this.domElement;if(this.object.isPerspectiveCamera){const a=this.object.position;at.copy(a).sub(this.target);let o=at.length();o*=Math.tan(this.object.fov/2*Math.PI/180),this._panLeft(2*n*o/i.clientHeight,this.object.matrix),this._panUp(2*t*o/i.clientHeight,this.object.matrix)}else this.object.isOrthographicCamera?(this._panLeft(n*(this.object.right-this.object.left)/this.object.zoom/i.clientWidth,this.object.matrix),this._panUp(t*(this.object.top-this.object.bottom)/this.object.zoom/i.clientHeight,this.object.matrix)):(console.warn("WARNING: OrbitControls.js encountered an unknown camera type - pan disabled."),this.enablePan=!1)}_dollyOut(n){this.object.isPerspectiveCamera||this.object.isOrthographicCamera?this._scale/=n:(console.warn("WARNING: OrbitControls.js encountered an unknown camera type - dolly/zoom disabled."),this.enableZoom=!1)}_dollyIn(n){this.object.isPerspectiveCamera||this.object.isOrthographicCamera?this._scale*=n:(console.warn("WARNING: OrbitControls.js encountered an unknown camera type - dolly/zoom disabled."),this.enableZoom=!1)}_updateZoomParameters(n,t){if(!this.zoomToCursor)return;this._performCursorZoom=!0;const i=this.domElement.getBoundingClientRect(),a=n-i.left,o=t-i.top,d=i.width,f=i.height;this._mouse.x=a/d*2-1,this._mouse.y=-(o/f)*2+1,this._dollyDirection.set(this._mouse.x,this._mouse.y,1).unproject(this.object).sub(this.object.position).normalize()}_clampDistance(n){return Math.max(this.minDistance,Math.min(this.maxDistance,n))}_handleMouseDownRotate(n){this._rotateStart.set(n.clientX,n.clientY)}_handleMouseDownDolly(n){this._updateZoomParameters(n.clientX,n.clientX),this._dollyStart.set(n.clientX,n.clientY)}_handleMouseDownPan(n){this._panStart.set(n.clientX,n.clientY)}_handleMouseMoveRotate(n){this._rotateEnd.set(n.clientX,n.clientY),this._rotateDelta.subVectors(this._rotateEnd,this._rotateStart).multiplyScalar(this.rotateSpeed);const t=this.domElement;this._rotateLeft(_t*this._rotateDelta.x/t.clientHeight),this._rotateUp(_t*this._rotateDelta.y/t.clientHeight),this._rotateStart.copy(this._rotateEnd),this.update()}_handleMouseMoveDolly(n){this._dollyEnd.set(n.clientX,n.clientY),this._dollyDelta.subVectors(this._dollyEnd,this._dollyStart),this._dollyDelta.y>0?this._dollyOut(this._getZoomScale(this._dollyDelta.y)):this._dollyDelta.y<0&&this._dollyIn(this._getZoomScale(this._dollyDelta.y)),this._dollyStart.copy(this._dollyEnd),this.update()}_handleMouseMovePan(n){this._panEnd.set(n.clientX,n.clientY),this._panDelta.subVectors(this._panEnd,this._panStart).multiplyScalar(this.panSpeed),this._pan(this._panDelta.x,this._panDelta.y),this._panStart.copy(this._panEnd),this.update()}_handleMouseWheel(n){this._updateZoomParameters(n.clientX,n.clientY),n.deltaY<0?this._dollyIn(this._getZoomScale(n.deltaY)):n.deltaY>0&&this._dollyOut(this._getZoomScale(n.deltaY)),this.update()}_handleKeyDown(n){let t=!1;switch(n.code){case this.keys.UP:n.ctrlKey||n.metaKey||n.shiftKey?this.enableRotate&&this._rotateUp(_t*this.keyRotateSpeed/this.domElement.clientHeight):this.enablePan&&this._pan(0,this.keyPanSpeed),t=!0;break;case this.keys.BOTTOM:n.ctrlKey||n.metaKey||n.shiftKey?this.enableRotate&&this._rotateUp(-_t*this.keyRotateSpeed/this.domElement.clientHeight):this.enablePan&&this._pan(0,-this.keyPanSpeed),t=!0;break;case this.keys.LEFT:n.ctrlKey||n.metaKey||n.shiftKey?this.enableRotate&&this._rotateLeft(_t*this.keyRotateSpeed/this.domElement.clientHeight):this.enablePan&&this._pan(this.keyPanSpeed,0),t=!0;break;case this.keys.RIGHT:n.ctrlKey||n.metaKey||n.shiftKey?this.enableRotate&&this._rotateLeft(-_t*this.keyRotateSpeed/this.domElement.clientHeight):this.enablePan&&this._pan(-this.keyPanSpeed,0),t=!0;break}t&&(n.preventDefault(),this.update())}_handleTouchStartRotate(n){if(this._pointers.length===1)this._rotateStart.set(n.pageX,n.pageY);else{const t=this._getSecondPointerPosition(n),i=.5*(n.pageX+t.x),a=.5*(n.pageY+t.y);this._rotateStart.set(i,a)}}_handleTouchStartPan(n){if(this._pointers.length===1)this._panStart.set(n.pageX,n.pageY);else{const t=this._getSecondPointerPosition(n),i=.5*(n.pageX+t.x),a=.5*(n.pageY+t.y);this._panStart.set(i,a)}}_handleTouchStartDolly(n){const t=this._getSecondPointerPosition(n),i=n.pageX-t.x,a=n.pageY-t.y,o=Math.sqrt(i*i+a*a);this._dollyStart.set(0,o)}_handleTouchStartDollyPan(n){this.enableZoom&&this._handleTouchStartDolly(n),this.enablePan&&this._handleTouchStartPan(n)}_handleTouchStartDollyRotate(n){this.enableZoom&&this._handleTouchStartDolly(n),this.enableRotate&&this._handleTouchStartRotate(n)}_handleTouchMoveRotate(n){if(this._pointers.length==1)this._rotateEnd.set(n.pageX,n.pageY);else{const i=this._getSecondPointerPosition(n),a=.5*(n.pageX+i.x),o=.5*(n.pageY+i.y);this._rotateEnd.set(a,o)}this._rotateDelta.subVectors(this._rotateEnd,this._rotateStart).multiplyScalar(this.rotateSpeed);const t=this.domElement;this._rotateLeft(_t*this._rotateDelta.x/t.clientHeight),this._rotateUp(_t*this._rotateDelta.y/t.clientHeight),this._rotateStart.copy(this._rotateEnd)}_handleTouchMovePan(n){if(this._pointers.length===1)this._panEnd.set(n.pageX,n.pageY);else{const t=this._getSecondPointerPosition(n),i=.5*(n.pageX+t.x),a=.5*(n.pageY+t.y);this._panEnd.set(i,a)}this._panDelta.subVectors(this._panEnd,this._panStart).multiplyScalar(this.panSpeed),this._pan(this._panDelta.x,this._panDelta.y),this._panStart.copy(this._panEnd)}_handleTouchMoveDolly(n){const t=this._getSecondPointerPosition(n),i=n.pageX-t.x,a=n.pageY-t.y,o=Math.sqrt(i*i+a*a);this._dollyEnd.set(0,o),this._dollyDelta.set(0,Math.pow(this._dollyEnd.y/this._dollyStart.y,this.zoomSpeed)),this._dollyOut(this._dollyDelta.y),this._dollyStart.copy(this._dollyEnd);const d=(n.pageX+t.x)*.5,f=(n.pageY+t.y)*.5;this._updateZoomParameters(d,f)}_handleTouchMoveDollyPan(n){this.enableZoom&&this._handleTouchMoveDolly(n),this.enablePan&&this._handleTouchMovePan(n)}_handleTouchMoveDollyRotate(n){this.enableZoom&&this._handleTouchMoveDolly(n),this.enableRotate&&this._handleTouchMoveRotate(n)}_addPointer(n){this._pointers.push(n.pointerId)}_removePointer(n){delete this._pointerPositions[n.pointerId];for(let t=0;t<this._pointers.length;t++)if(this._pointers[t]==n.pointerId){this._pointers.splice(t,1);return}}_isTrackingPointer(n){for(let t=0;t<this._pointers.length;t++)if(this._pointers[t]==n.pointerId)return!0;return!1}_trackPointer(n){let t=this._pointerPositions[n.pointerId];t===void 0&&(t=new Ye,this._pointerPositions[n.pointerId]=t),t.set(n.pageX,n.pageY)}_getSecondPointerPosition(n){const t=n.pointerId===this._pointers[0]?this._pointers[1]:this._pointers[0];return this._pointerPositions[t]}_customWheelEvent(n){const t=n.deltaMode,i={clientX:n.clientX,clientY:n.clientY,deltaY:n.deltaY};switch(t){case 1:i.deltaY*=16;break;case 2:i.deltaY*=100;break}return n.ctrlKey&&!this._controlActive&&(i.deltaY*=10),i}}function Ud(e){this.enabled!==!1&&(this._pointers.length===0&&(this.domElement.setPointerCapture(e.pointerId),this.domElement.addEventListener("pointermove",this._onPointerMove),this.domElement.addEventListener("pointerup",this._onPointerUp)),!this._isTrackingPointer(e)&&(this._addPointer(e),e.pointerType==="touch"?this._onTouchStart(e):this._onMouseDown(e)))}function yd(e){this.enabled!==!1&&(e.pointerType==="touch"?this._onTouchMove(e):this._onMouseMove(e))}function Id(e){switch(this._removePointer(e),this._pointers.length){case 0:this.domElement.releasePointerCapture(e.pointerId),this.domElement.removeEventListener("pointermove",this._onPointerMove),this.domElement.removeEventListener("pointerup",this._onPointerUp),this.dispatchEvent(ua),this.state=ze.NONE;break;case 1:const n=this._pointers[0],t=this._pointerPositions[n];this._onTouchStart({pointerId:n,pageX:t.x,pageY:t.y});break}}function Nd(e){let n;switch(e.button){case 0:n=this.mouseButtons.LEFT;break;case 1:n=this.mouseButtons.MIDDLE;break;case 2:n=this.mouseButtons.RIGHT;break;default:n=-1}switch(n){case en.DOLLY:if(this.enableZoom===!1)return;this._handleMouseDownDolly(e),this.state=ze.DOLLY;break;case en.ROTATE:if(e.ctrlKey||e.metaKey||e.shiftKey){if(this.enablePan===!1)return;this._handleMouseDownPan(e),this.state=ze.PAN}else{if(this.enableRotate===!1)return;this._handleMouseDownRotate(e),this.state=ze.ROTATE}break;case en.PAN:if(e.ctrlKey||e.metaKey||e.shiftKey){if(this.enableRotate===!1)return;this._handleMouseDownRotate(e),this.state=ze.ROTATE}else{if(this.enablePan===!1)return;this._handleMouseDownPan(e),this.state=ze.PAN}break;default:this.state=ze.NONE}this.state!==ze.NONE&&this.dispatchEvent(vi)}function Od(e){switch(this.state){case ze.ROTATE:if(this.enableRotate===!1)return;this._handleMouseMoveRotate(e);break;case ze.DOLLY:if(this.enableZoom===!1)return;this._handleMouseMoveDolly(e);break;case ze.PAN:if(this.enablePan===!1)return;this._handleMouseMovePan(e);break}}function Fd(e){this.enabled===!1||this.enableZoom===!1||this.state!==ze.NONE||(e.preventDefault(),this.dispatchEvent(vi),this._handleMouseWheel(this._customWheelEvent(e)),this.dispatchEvent(ua))}function Bd(e){this.enabled!==!1&&this._handleKeyDown(e)}function Hd(e){switch(this._trackPointer(e),this._pointers.length){case 1:switch(this.touches.ONE){case $t.ROTATE:if(this.enableRotate===!1)return;this._handleTouchStartRotate(e),this.state=ze.TOUCH_ROTATE;break;case $t.PAN:if(this.enablePan===!1)return;this._handleTouchStartPan(e),this.state=ze.TOUCH_PAN;break;default:this.state=ze.NONE}break;case 2:switch(this.touches.TWO){case $t.DOLLY_PAN:if(this.enableZoom===!1&&this.enablePan===!1)return;this._handleTouchStartDollyPan(e),this.state=ze.TOUCH_DOLLY_PAN;break;case $t.DOLLY_ROTATE:if(this.enableZoom===!1&&this.enableRotate===!1)return;this._handleTouchStartDollyRotate(e),this.state=ze.TOUCH_DOLLY_ROTATE;break;default:this.state=ze.NONE}break;default:this.state=ze.NONE}this.state!==ze.NONE&&this.dispatchEvent(vi)}function Gd(e){switch(this._trackPointer(e),this.state){case ze.TOUCH_ROTATE:if(this.enableRotate===!1)return;this._handleTouchMoveRotate(e),this.update();break;case ze.TOUCH_PAN:if(this.enablePan===!1)return;this._handleTouchMovePan(e),this.update();break;case ze.TOUCH_DOLLY_PAN:if(this.enableZoom===!1&&this.enablePan===!1)return;this._handleTouchMoveDollyPan(e),this.update();break;case ze.TOUCH_DOLLY_ROTATE:if(this.enableZoom===!1&&this.enableRotate===!1)return;this._handleTouchMoveDollyRotate(e),this.update();break;default:this.state=ze.NONE}}function Vd(e){this.enabled!==!1&&e.preventDefault()}function zd(e){e.key==="Control"&&(this._controlActive=!0,this.domElement.getRootNode().addEventListener("keyup",this._interceptControlUp,{passive:!0,capture:!0}))}function kd(e){e.key==="Control"&&(this._controlActive=!1,this.domElement.getRootNode().removeEventListener("keyup",this._interceptControlUp,{passive:!0,capture:!0}))}function Qd(e,n=!1){const t=e[0].index!==null,i=new Set(Object.keys(e[0].attributes)),a=new Set(Object.keys(e[0].morphAttributes)),o={},d={},f=e[0].morphTargetsRelative,b=new In;let M=0;for(let T=0;T<e.length;++T){const v=e[T];let E=0;if(t!==(v.index!==null))return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+T+". All geometries must have compatible attributes; make sure index attribute exists among all geometries, or in none of them."),null;for(const x in v.attributes){if(!i.has(x))return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+T+'. All geometries must have compatible attributes; make sure "'+x+'" attribute exists among all geometries, or in none of them.'),null;o[x]===void 0&&(o[x]=[]),o[x].push(v.attributes[x]),E++}if(E!==i.size)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+T+". Make sure all geometries have the same number of attributes."),null;if(f!==v.morphTargetsRelative)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+T+". .morphTargetsRelative must be consistent throughout all geometries."),null;for(const x in v.morphAttributes){if(!a.has(x))return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+T+".  .morphAttributes must be consistent throughout all geometries."),null;d[x]===void 0&&(d[x]=[]),d[x].push(v.morphAttributes[x])}if(n){let x;if(t)x=v.index.count;else if(v.attributes.position!==void 0)x=v.attributes.position.count;else return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed with geometry at index "+T+". The geometry must have either an index or a position attribute"),null;b.addGroup(M,x,T),M+=x}}if(t){let T=0;const v=[];for(let E=0;E<e.length;++E){const x=e[E].index;for(let N=0;N<x.count;++N)v.push(x.getX(N)+T);T+=e[E].attributes.position.count}b.setIndex(v)}for(const T in o){const v=Nr(o[T]);if(!v)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed while trying to merge the "+T+" attribute."),null;b.setAttribute(T,v)}for(const T in d){const v=d[T][0].length;if(v===0)break;b.morphAttributes=b.morphAttributes||{},b.morphAttributes[T]=[];for(let E=0;E<v;++E){const x=[];for(let U=0;U<d[T].length;++U)x.push(d[T][U][E]);const N=Nr(x);if(!N)return console.error("THREE.BufferGeometryUtils: .mergeGeometries() failed while trying to merge the "+T+" morphAttribute."),null;b.morphAttributes[T].push(N)}}return b}function Nr(e){let n,t,i,a=-1,o=0;for(let M=0;M<e.length;++M){const T=e[M];if(n===void 0&&(n=T.array.constructor),n!==T.array.constructor)return console.error("THREE.BufferGeometryUtils: .mergeAttributes() failed. BufferAttribute.array must be of consistent array types across matching attributes."),null;if(t===void 0&&(t=T.itemSize),t!==T.itemSize)return console.error("THREE.BufferGeometryUtils: .mergeAttributes() failed. BufferAttribute.itemSize must be consistent across matching attributes."),null;if(i===void 0&&(i=T.normalized),i!==T.normalized)return console.error("THREE.BufferGeometryUtils: .mergeAttributes() failed. BufferAttribute.normalized must be consistent across matching attributes."),null;if(a===-1&&(a=T.gpuType),a!==T.gpuType)return console.error("THREE.BufferGeometryUtils: .mergeAttributes() failed. BufferAttribute.gpuType must be consistent across matching attributes."),null;o+=T.count*t}const d=new n(o),f=new dn(d,t,i);let b=0;for(let M=0;M<e.length;++M){const T=e[M];if(T.isInterleavedBufferAttribute){const v=b/t;for(let E=0,x=T.count;E<x;E++)for(let N=0;N<t;N++){const U=T.getComponent(E,N);f.setComponent(E+v,N,U)}}else d.set(T.array,b);b+=T.count*t}return a!==void 0&&(f.gpuType=a),f}const Or=new _i,xn=new Ce;class pa extends Wo{constructor(){super(),this.isLineSegmentsGeometry=!0,this.type="LineSegmentsGeometry";const n=[-1,2,0,1,2,0,-1,1,0,1,1,0,-1,0,0,1,0,0,-1,-1,0,1,-1,0],t=[-1,2,1,2,-1,1,1,1,-1,-1,1,-1,-1,-2,1,-2],i=[0,2,1,2,3,1,2,4,3,4,5,3,4,6,5,6,7,5];this.setIndex(i),this.setAttribute("position",new Lt(n,3)),this.setAttribute("uv",new Lt(t,2))}applyMatrix4(n){const t=this.attributes.instanceStart,i=this.attributes.instanceEnd;return t!==void 0&&(t.applyMatrix4(n),i.applyMatrix4(n),t.needsUpdate=!0),this.boundingBox!==null&&this.computeBoundingBox(),this.boundingSphere!==null&&this.computeBoundingSphere(),this}setPositions(n){let t;n instanceof Float32Array?t=n:Array.isArray(n)&&(t=new Float32Array(n));const i=new ui(t,6,1);return this.setAttribute("instanceStart",new Qt(i,3,0)),this.setAttribute("instanceEnd",new Qt(i,3,3)),this.instanceCount=this.attributes.instanceStart.count,this.computeBoundingBox(),this.computeBoundingSphere(),this}setColors(n){let t;n instanceof Float32Array?t=n:Array.isArray(n)&&(t=new Float32Array(n));const i=new ui(t,6,1);return this.setAttribute("instanceColorStart",new Qt(i,3,0)),this.setAttribute("instanceColorEnd",new Qt(i,3,3)),this}fromWireframeGeometry(n){return this.setPositions(n.attributes.position.array),this}fromEdgesGeometry(n){return this.setPositions(n.attributes.position.array),this}fromMesh(n){return this.fromWireframeGeometry(new Xo(n.geometry)),this}fromLineSegments(n){const t=n.geometry;return this.setPositions(t.attributes.position.array),this}computeBoundingBox(){this.boundingBox===null&&(this.boundingBox=new _i);const n=this.attributes.instanceStart,t=this.attributes.instanceEnd;n!==void 0&&t!==void 0&&(this.boundingBox.setFromBufferAttribute(n),Or.setFromBufferAttribute(t),this.boundingBox.union(Or))}computeBoundingSphere(){this.boundingSphere===null&&(this.boundingSphere=new oa),this.boundingBox===null&&this.computeBoundingBox();const n=this.attributes.instanceStart,t=this.attributes.instanceEnd;if(n!==void 0&&t!==void 0){const i=this.boundingSphere.center;this.boundingBox.getCenter(i);let a=0;for(let o=0,d=n.count;o<d;o++)xn.fromBufferAttribute(n,o),a=Math.max(a,i.distanceToSquared(xn)),xn.fromBufferAttribute(t,o),a=Math.max(a,i.distanceToSquared(xn));this.boundingSphere.radius=Math.sqrt(a),isNaN(this.boundingSphere.radius)&&console.error("THREE.LineSegmentsGeometry.computeBoundingSphere(): Computed radius is NaN. The instanced position data is likely to have NaN values.",this)}}toJSON(){}}ne.line={worldUnits:{value:1},linewidth:{value:1},resolution:{value:new Ye(1,1)},dashOffset:{value:0},dashScale:{value:1},dashSize:{value:1},gapSize:{value:1}};St.line={uniforms:mi.merge([ne.common,ne.fog,ne.line]),vertexShader:`
		#include <common>
		#include <color_pars_vertex>
		#include <fog_pars_vertex>
		#include <logdepthbuf_pars_vertex>
		#include <clipping_planes_pars_vertex>

		uniform float linewidth;
		uniform vec2 resolution;

		attribute vec3 instanceStart;
		attribute vec3 instanceEnd;

		attribute vec3 instanceColorStart;
		attribute vec3 instanceColorEnd;

		#ifdef WORLD_UNITS

			varying vec4 worldPos;
			varying vec3 worldStart;
			varying vec3 worldEnd;

			#ifdef USE_DASH

				varying vec2 vUv;

			#endif

		#else

			varying vec2 vUv;

		#endif

		#ifdef USE_DASH

			uniform float dashScale;
			attribute float instanceDistanceStart;
			attribute float instanceDistanceEnd;
			varying float vLineDistance;

		#endif

		void trimSegment( const in vec4 start, inout vec4 end ) {

			// trim end segment so it terminates between the camera plane and the near plane

			// conservative estimate of the near plane
			float a = projectionMatrix[ 2 ][ 2 ]; // 3nd entry in 3th column
			float b = projectionMatrix[ 3 ][ 2 ]; // 3nd entry in 4th column
			float nearEstimate = - 0.5 * b / a;

			float alpha = ( nearEstimate - start.z ) / ( end.z - start.z );

			end.xyz = mix( start.xyz, end.xyz, alpha );

		}

		void main() {

			#ifdef USE_COLOR

				vColor.xyz = ( position.y < 0.5 ) ? instanceColorStart : instanceColorEnd;

			#endif

			#ifdef USE_DASH

				vLineDistance = ( position.y < 0.5 ) ? dashScale * instanceDistanceStart : dashScale * instanceDistanceEnd;
				vUv = uv;

			#endif

			float aspect = resolution.x / resolution.y;

			// camera space
			vec4 start = modelViewMatrix * vec4( instanceStart, 1.0 );
			vec4 end = modelViewMatrix * vec4( instanceEnd, 1.0 );

			#ifdef WORLD_UNITS

				worldStart = start.xyz;
				worldEnd = end.xyz;

			#else

				vUv = uv;

			#endif

			// special case for perspective projection, and segments that terminate either in, or behind, the camera plane
			// clearly the gpu firmware has a way of addressing this issue when projecting into ndc space
			// but we need to perform ndc-space calculations in the shader, so we must address this issue directly
			// perhaps there is a more elegant solution -- WestLangley

			bool perspective = ( projectionMatrix[ 2 ][ 3 ] == - 1.0 ); // 4th entry in the 3rd column

			if ( perspective ) {

				if ( start.z < 0.0 && end.z >= 0.0 ) {

					trimSegment( start, end );

				} else if ( end.z < 0.0 && start.z >= 0.0 ) {

					trimSegment( end, start );

				}

			}

			// clip space
			vec4 clipStart = projectionMatrix * start;
			vec4 clipEnd = projectionMatrix * end;

			// ndc space
			vec3 ndcStart = clipStart.xyz / clipStart.w;
			vec3 ndcEnd = clipEnd.xyz / clipEnd.w;

			// direction
			vec2 dir = ndcEnd.xy - ndcStart.xy;

			// account for clip-space aspect ratio
			dir.x *= aspect;
			dir = normalize( dir );

			#ifdef WORLD_UNITS

				vec3 worldDir = normalize( end.xyz - start.xyz );
				vec3 tmpFwd = normalize( mix( start.xyz, end.xyz, 0.5 ) );
				vec3 worldUp = normalize( cross( worldDir, tmpFwd ) );
				vec3 worldFwd = cross( worldDir, worldUp );
				worldPos = position.y < 0.5 ? start: end;

				// height offset
				float hw = linewidth * 0.5;
				worldPos.xyz += position.x < 0.0 ? hw * worldUp : - hw * worldUp;

				// don't extend the line if we're rendering dashes because we
				// won't be rendering the endcaps
				#ifndef USE_DASH

					// cap extension
					worldPos.xyz += position.y < 0.5 ? - hw * worldDir : hw * worldDir;

					// add width to the box
					worldPos.xyz += worldFwd * hw;

					// endcaps
					if ( position.y > 1.0 || position.y < 0.0 ) {

						worldPos.xyz -= worldFwd * 2.0 * hw;

					}

				#endif

				// project the worldpos
				vec4 clip = projectionMatrix * worldPos;

				// shift the depth of the projected points so the line
				// segments overlap neatly
				vec3 clipPose = ( position.y < 0.5 ) ? ndcStart : ndcEnd;
				clip.z = clipPose.z * clip.w;

			#else

				vec2 offset = vec2( dir.y, - dir.x );
				// undo aspect ratio adjustment
				dir.x /= aspect;
				offset.x /= aspect;

				// sign flip
				if ( position.x < 0.0 ) offset *= - 1.0;

				// endcaps
				if ( position.y < 0.0 ) {

					offset += - dir;

				} else if ( position.y > 1.0 ) {

					offset += dir;

				}

				// adjust for linewidth
				offset *= linewidth;

				// adjust for clip-space to screen-space conversion // maybe resolution should be based on viewport ...
				offset /= resolution.y;

				// select end
				vec4 clip = ( position.y < 0.5 ) ? clipStart : clipEnd;

				// back to clip space
				offset *= clip.w;

				clip.xy += offset;

			#endif

			gl_Position = clip;

			vec4 mvPosition = ( position.y < 0.5 ) ? start : end; // this is an approximation

			#include <logdepthbuf_vertex>
			#include <clipping_planes_vertex>
			#include <fog_vertex>

		}
		`,fragmentShader:`
		uniform vec3 diffuse;
		uniform float opacity;
		uniform float linewidth;

		#ifdef USE_DASH

			uniform float dashOffset;
			uniform float dashSize;
			uniform float gapSize;

		#endif

		varying float vLineDistance;

		#ifdef WORLD_UNITS

			varying vec4 worldPos;
			varying vec3 worldStart;
			varying vec3 worldEnd;

			#ifdef USE_DASH

				varying vec2 vUv;

			#endif

		#else

			varying vec2 vUv;

		#endif

		#include <common>
		#include <color_pars_fragment>
		#include <fog_pars_fragment>
		#include <logdepthbuf_pars_fragment>
		#include <clipping_planes_pars_fragment>

		vec2 closestLineToLine(vec3 p1, vec3 p2, vec3 p3, vec3 p4) {

			float mua;
			float mub;

			vec3 p13 = p1 - p3;
			vec3 p43 = p4 - p3;

			vec3 p21 = p2 - p1;

			float d1343 = dot( p13, p43 );
			float d4321 = dot( p43, p21 );
			float d1321 = dot( p13, p21 );
			float d4343 = dot( p43, p43 );
			float d2121 = dot( p21, p21 );

			float denom = d2121 * d4343 - d4321 * d4321;

			float numer = d1343 * d4321 - d1321 * d4343;

			mua = numer / denom;
			mua = clamp( mua, 0.0, 1.0 );
			mub = ( d1343 + d4321 * ( mua ) ) / d4343;
			mub = clamp( mub, 0.0, 1.0 );

			return vec2( mua, mub );

		}

		void main() {

			float alpha = opacity;
			vec4 diffuseColor = vec4( diffuse, alpha );

			#include <clipping_planes_fragment>

			#ifdef USE_DASH

				if ( vUv.y < - 1.0 || vUv.y > 1.0 ) discard; // discard endcaps

				if ( mod( vLineDistance + dashOffset, dashSize + gapSize ) > dashSize ) discard; // todo - FIX

			#endif

			#ifdef WORLD_UNITS

				// Find the closest points on the view ray and the line segment
				vec3 rayEnd = normalize( worldPos.xyz ) * 1e5;
				vec3 lineDir = worldEnd - worldStart;
				vec2 params = closestLineToLine( worldStart, worldEnd, vec3( 0.0, 0.0, 0.0 ), rayEnd );

				vec3 p1 = worldStart + lineDir * params.x;
				vec3 p2 = rayEnd * params.y;
				vec3 delta = p1 - p2;
				float len = length( delta );
				float norm = len / linewidth;

				#ifndef USE_DASH

					#ifdef USE_ALPHA_TO_COVERAGE

						float dnorm = fwidth( norm );
						alpha = 1.0 - smoothstep( 0.5 - dnorm, 0.5 + dnorm, norm );

					#else

						if ( norm > 0.5 ) {

							discard;

						}

					#endif

				#endif

			#else

				#ifdef USE_ALPHA_TO_COVERAGE

					// artifacts appear on some hardware if a derivative is taken within a conditional
					float a = vUv.x;
					float b = ( vUv.y > 0.0 ) ? vUv.y - 1.0 : vUv.y + 1.0;
					float len2 = a * a + b * b;
					float dlen = fwidth( len2 );

					if ( abs( vUv.y ) > 1.0 ) {

						alpha = 1.0 - smoothstep( 1.0 - dlen, 1.0 + dlen, len2 );

					}

				#else

					if ( abs( vUv.y ) > 1.0 ) {

						float a = vUv.x;
						float b = ( vUv.y > 0.0 ) ? vUv.y - 1.0 : vUv.y + 1.0;
						float len2 = a * a + b * b;

						if ( len2 > 1.0 ) discard;

					}

				#endif

			#endif

			#include <logdepthbuf_fragment>
			#include <color_fragment>

			gl_FragColor = vec4( diffuseColor.rgb, alpha );

			#include <tonemapping_fragment>
			#include <colorspace_fragment>
			#include <fog_fragment>
			#include <premultiplied_alpha_fragment>

		}
		`};class ha extends Ot{constructor(n){super({type:"LineMaterial",uniforms:mi.clone(St.line.uniforms),vertexShader:St.line.vertexShader,fragmentShader:St.line.fragmentShader,clipping:!0}),this.isLineMaterial=!0,this.setValues(n)}get color(){return this.uniforms.diffuse.value}set color(n){this.uniforms.diffuse.value=n}get worldUnits(){return"WORLD_UNITS"in this.defines}set worldUnits(n){n===!0?this.defines.WORLD_UNITS="":delete this.defines.WORLD_UNITS}get linewidth(){return this.uniforms.linewidth.value}set linewidth(n){this.uniforms.linewidth&&(this.uniforms.linewidth.value=n)}get dashed(){return"USE_DASH"in this.defines}set dashed(n){n===!0!==this.dashed&&(this.needsUpdate=!0),n===!0?this.defines.USE_DASH="":delete this.defines.USE_DASH}get dashScale(){return this.uniforms.dashScale.value}set dashScale(n){this.uniforms.dashScale.value=n}get dashSize(){return this.uniforms.dashSize.value}set dashSize(n){this.uniforms.dashSize.value=n}get dashOffset(){return this.uniforms.dashOffset.value}set dashOffset(n){this.uniforms.dashOffset.value=n}get gapSize(){return this.uniforms.gapSize.value}set gapSize(n){this.uniforms.gapSize.value=n}get opacity(){return this.uniforms.opacity.value}set opacity(n){this.uniforms&&(this.uniforms.opacity.value=n)}get resolution(){return this.uniforms.resolution.value}set resolution(n){this.uniforms.resolution.value.copy(n)}get alphaToCoverage(){return"USE_ALPHA_TO_COVERAGE"in this.defines}set alphaToCoverage(n){this.defines&&(n===!0!==this.alphaToCoverage&&(this.needsUpdate=!0),n===!0?this.defines.USE_ALPHA_TO_COVERAGE="":delete this.defines.USE_ALPHA_TO_COVERAGE)}}const Qn=new ot,Fr=new Ce,Br=new Ce,ft=new ot,dt=new ot,bt=new ot,Jn=new Ce,ei=new tn,ut=new Yo,Hr=new Ce,An=new _i,Rn=new oa,Ct=new ot;let Pt,Xt;function Gr(e,n,t){return Ct.set(0,0,-n,1).applyMatrix4(e.projectionMatrix),Ct.multiplyScalar(1/Ct.w),Ct.x=Xt/t.width,Ct.y=Xt/t.height,Ct.applyMatrix4(e.projectionMatrixInverse),Ct.multiplyScalar(1/Ct.w),Math.abs(Math.max(Ct.x,Ct.y))}function Wd(e,n){const t=e.matrixWorld,i=e.geometry,a=i.attributes.instanceStart,o=i.attributes.instanceEnd,d=Math.min(i.instanceCount,a.count);for(let f=0,b=d;f<b;f++){ut.start.fromBufferAttribute(a,f),ut.end.fromBufferAttribute(o,f),ut.applyMatrix4(t);const M=new Ce,T=new Ce;Pt.distanceSqToSegment(ut.start,ut.end,T,M),T.distanceTo(M)<Xt*.5&&n.push({point:T,pointOnLine:M,distance:Pt.origin.distanceTo(T),object:e,face:null,faceIndex:f,uv:null,uv1:null})}}function Xd(e,n,t){const i=n.projectionMatrix,o=e.material.resolution,d=e.matrixWorld,f=e.geometry,b=f.attributes.instanceStart,M=f.attributes.instanceEnd,T=Math.min(f.instanceCount,b.count),v=-n.near;Pt.at(1,bt),bt.w=1,bt.applyMatrix4(n.matrixWorldInverse),bt.applyMatrix4(i),bt.multiplyScalar(1/bt.w),bt.x*=o.x/2,bt.y*=o.y/2,bt.z=0,Jn.copy(bt),ei.multiplyMatrices(n.matrixWorldInverse,d);for(let E=0,x=T;E<x;E++){if(ft.fromBufferAttribute(b,E),dt.fromBufferAttribute(M,E),ft.w=1,dt.w=1,ft.applyMatrix4(ei),dt.applyMatrix4(ei),ft.z>v&&dt.z>v)continue;if(ft.z>v){const _=ft.z-dt.z,m=(ft.z-v)/_;ft.lerp(dt,m)}else if(dt.z>v){const _=dt.z-ft.z,m=(dt.z-v)/_;dt.lerp(ft,m)}ft.applyMatrix4(i),dt.applyMatrix4(i),ft.multiplyScalar(1/ft.w),dt.multiplyScalar(1/dt.w),ft.x*=o.x/2,ft.y*=o.y/2,dt.x*=o.x/2,dt.y*=o.y/2,ut.start.copy(ft),ut.start.z=0,ut.end.copy(dt),ut.end.z=0;const U=ut.closestPointToPointParameter(Jn,!0);ut.at(U,Hr);const s=aa.lerp(ft.z,dt.z,U),r=s>=-1&&s<=1,S=Jn.distanceTo(Hr)<Xt*.5;if(r&&S){ut.start.fromBufferAttribute(b,E),ut.end.fromBufferAttribute(M,E),ut.start.applyMatrix4(d),ut.end.applyMatrix4(d);const _=new Ce,m=new Ce;Pt.distanceSqToSegment(ut.start,ut.end,m,_),t.push({point:m,pointOnLine:_,distance:Pt.origin.distanceTo(m),object:e,face:null,faceIndex:E,uv:null,uv1:null})}}}class Yd extends It{constructor(n=new pa,t=new ha({color:Math.random()*16777215})){super(n,t),this.isLineSegments2=!0,this.type="LineSegments2"}computeLineDistances(){const n=this.geometry,t=n.attributes.instanceStart,i=n.attributes.instanceEnd,a=new Float32Array(2*t.count);for(let d=0,f=0,b=t.count;d<b;d++,f+=2)Fr.fromBufferAttribute(t,d),Br.fromBufferAttribute(i,d),a[f]=f===0?0:a[f-1],a[f+1]=a[f]+Fr.distanceTo(Br);const o=new ui(a,2,1);return n.setAttribute("instanceDistanceStart",new Qt(o,1,0)),n.setAttribute("instanceDistanceEnd",new Qt(o,1,1)),this}raycast(n,t){const i=this.material.worldUnits,a=n.camera;a===null&&!i&&console.error('LineSegments2: "Raycaster.camera" needs to be set in order to raycast against LineSegments2 while worldUnits is set to false.');const o=n.params.Line2!==void 0&&n.params.Line2.threshold||0;Pt=n.ray;const d=this.matrixWorld,f=this.geometry,b=this.material;Xt=b.linewidth+o,f.boundingSphere===null&&f.computeBoundingSphere(),Rn.copy(f.boundingSphere).applyMatrix4(d);let M;if(i)M=Xt*.5;else{const v=Math.max(a.near,Rn.distanceToPoint(Pt.origin));M=Gr(a,v,b.resolution)}if(Rn.radius+=M,Pt.intersectsSphere(Rn)===!1)return;f.boundingBox===null&&f.computeBoundingBox(),An.copy(f.boundingBox).applyMatrix4(d);let T;if(i)T=Xt*.5;else{const v=Math.max(a.near,An.distanceToPoint(Pt.origin));T=Gr(a,v,b.resolution)}An.expandByScalar(T),Pt.intersectsBox(An)!==!1&&(i?Wd(this,t):Xd(this,a,t))}onBeforeRender(n){const t=this.material.uniforms;t&&t.resolution&&(n.getViewport(Qn),this.material.uniforms.resolution.value.set(Qn.z,Qn.w))}}class Kd extends pa{constructor(){super(),this.isLineGeometry=!0,this.type="LineGeometry"}setPositions(n){const t=n.length-3,i=new Float32Array(2*t);for(let a=0;a<t;a+=3)i[2*a]=n[a],i[2*a+1]=n[a+1],i[2*a+2]=n[a+2],i[2*a+3]=n[a+3],i[2*a+4]=n[a+4],i[2*a+5]=n[a+5];return super.setPositions(i),this}setColors(n){const t=n.length-3,i=new Float32Array(2*t);for(let a=0;a<t;a+=3)i[2*a]=n[a],i[2*a+1]=n[a+1],i[2*a+2]=n[a+2],i[2*a+3]=n[a+3],i[2*a+4]=n[a+4],i[2*a+5]=n[a+5];return super.setColors(i),this}setFromPoints(n){const t=n.length-1,i=new Float32Array(6*t);for(let a=0;a<t;a++)i[6*a]=n[a].x,i[6*a+1]=n[a].y,i[6*a+2]=n[a].z||0,i[6*a+3]=n[a+1].x,i[6*a+4]=n[a+1].y,i[6*a+5]=n[a+1].z||0;return super.setPositions(i),this}fromLine(n){const t=n.geometry;return this.setPositions(t.attributes.position.array),this}}class Jd extends Yd{constructor(n=new Kd,t=new ha({color:Math.random()*16777215})){super(n,t),this.isLine2=!0,this.type="Line2"}}const gt=new Ze;class eu extends Ko{constructor(n){super(n),this.propertyNameMapping={},this.customPropertyMapping={}}load(n,t,i,a){const o=this,d=new qo(this.manager);d.setPath(this.path),d.setResponseType("arraybuffer"),d.setRequestHeader(this.requestHeader),d.setWithCredentials(this.withCredentials),d.load(n,function(f){try{t(o.parse(f))}catch(b){a?a(b):console.error(b),o.manager.itemError(n)}},i,a)}setPropertyNameMapping(n){this.propertyNameMapping=n}setCustomPropertyNameMapping(n){this.customPropertyMapping=n}parse(n){function t(s,r=0){const S=/^ply([\s\S]*)end_header(\r\n|\r|\n)/;let _="";const m=S.exec(s);m!==null&&(_=m[1]);const D={comments:[],elements:[],headerLength:r,objInfo:""},A=_.split(/\r\n|\r|\n/);let P;function H(p,u){const C={type:p[0]};return C.type==="list"?(C.name=p[3],C.countType=p[1],C.itemType=p[2]):C.name=p[1],C.name in u&&(C.name=u[C.name]),C}for(let p=0;p<A.length;p++){let u=A[p];if(u=u.trim(),u==="")continue;const C=u.split(/\s+/),F=C.shift();switch(u=C.join(" "),F){case"format":D.format=C[0],D.version=C[1];break;case"comment":D.comments.push(u);break;case"element":P!==void 0&&D.elements.push(P),P={},P.name=C[0],P.count=parseInt(C[1]),P.properties=[];break;case"property":P.properties.push(H(C,U.propertyNameMapping));break;case"obj_info":D.objInfo=u;break;default:console.log("unhandled",F,C)}}return P!==void 0&&D.elements.push(P),D}function i(s,r){switch(r){case"char":case"uchar":case"short":case"ushort":case"int":case"uint":case"int8":case"uint8":case"int16":case"uint16":case"int32":case"uint32":return parseInt(s);case"float":case"double":case"float32":case"float64":return parseFloat(s)}}function a(s,r){const S={};for(let _=0;_<s.length;_++){if(r.empty())return null;if(s[_].type==="list"){const m=[],D=i(r.next(),s[_].countType);for(let A=0;A<D;A++){if(r.empty())return null;m.push(i(r.next(),s[_].itemType))}S[s[_].name]=m}else S[s[_].name]=i(r.next(),s[_].type)}return S}function o(){const s={indices:[],vertices:[],normals:[],uvs:[],faceVertexUvs:[],colors:[],faceVertexColors:[]};for(const r of Object.keys(U.customPropertyMapping))s[r]=[];return s}function d(s){const r=s.map(_=>_.name);function S(_){for(let m=0,D=_.length;m<D;m++){const A=_[m];if(r.includes(A))return A}return null}return{attrX:S(["x","px","posx"])||"x",attrY:S(["y","py","posy"])||"y",attrZ:S(["z","pz","posz"])||"z",attrNX:S(["nx","normalx"]),attrNY:S(["ny","normaly"]),attrNZ:S(["nz","normalz"]),attrS:S(["s","u","texture_u","tx"]),attrT:S(["t","v","texture_v","ty"]),attrR:S(["red","diffuse_red","r","diffuse_r"]),attrG:S(["green","diffuse_green","g","diffuse_g"]),attrB:S(["blue","diffuse_blue","b","diffuse_b"])}}function f(s,r){const S=o(),_=/end_header\s+(\S[\s\S]*\S|\S)\s*$/;let m,D;(D=_.exec(s))!==null?m=D[1].split(/\s+/):m=[];const A=new qd(m);e:for(let P=0;P<r.elements.length;P++){const H=r.elements[P],p=d(H.properties);for(let u=0;u<H.count;u++){const C=a(H.properties,A);if(!C)break e;M(S,H.name,C,p)}}return b(S)}function b(s){let r=new In;s.indices.length>0&&r.setIndex(s.indices),r.setAttribute("position",new Lt(s.vertices,3)),s.normals.length>0&&r.setAttribute("normal",new Lt(s.normals,3)),s.uvs.length>0&&r.setAttribute("uv",new Lt(s.uvs,2)),s.colors.length>0&&r.setAttribute("color",new Lt(s.colors,3)),(s.faceVertexUvs.length>0||s.faceVertexColors.length>0)&&(r=r.toNonIndexed(),s.faceVertexUvs.length>0&&r.setAttribute("uv",new Lt(s.faceVertexUvs,2)),s.faceVertexColors.length>0&&r.setAttribute("color",new Lt(s.faceVertexColors,3)));for(const S of Object.keys(U.customPropertyMapping))s[S].length>0&&r.setAttribute(S,new Lt(s[S],U.customPropertyMapping[S].length));return r.computeBoundingSphere(),r}function M(s,r,S,_){if(r==="vertex"){s.vertices.push(S[_.attrX],S[_.attrY],S[_.attrZ]),_.attrNX!==null&&_.attrNY!==null&&_.attrNZ!==null&&s.normals.push(S[_.attrNX],S[_.attrNY],S[_.attrNZ]),_.attrS!==null&&_.attrT!==null&&s.uvs.push(S[_.attrS],S[_.attrT]),_.attrR!==null&&_.attrG!==null&&_.attrB!==null&&(gt.setRGB(S[_.attrR]/255,S[_.attrG]/255,S[_.attrB]/255,ti),s.colors.push(gt.r,gt.g,gt.b));for(const m of Object.keys(U.customPropertyMapping))for(const D of U.customPropertyMapping[m])s[m].push(S[D])}else if(r==="face"){const m=S.vertex_indices||S.vertex_index,D=S.texcoord;m.length===3?(s.indices.push(m[0],m[1],m[2]),D&&D.length===6&&(s.faceVertexUvs.push(D[0],D[1]),s.faceVertexUvs.push(D[2],D[3]),s.faceVertexUvs.push(D[4],D[5]))):m.length===4&&(s.indices.push(m[0],m[1],m[3]),s.indices.push(m[1],m[2],m[3])),_.attrR!==null&&_.attrG!==null&&_.attrB!==null&&(gt.setRGB(S[_.attrR]/255,S[_.attrG]/255,S[_.attrB]/255,ti),s.faceVertexColors.push(gt.r,gt.g,gt.b),s.faceVertexColors.push(gt.r,gt.g,gt.b),s.faceVertexColors.push(gt.r,gt.g,gt.b))}}function T(s,r){const S={};let _=0;for(let m=0;m<r.length;m++){const D=r[m],A=D.valueReader;if(D.type==="list"){const P=[],H=D.countReader.read(s+_);_+=D.countReader.size;for(let p=0;p<H;p++)P.push(A.read(s+_)),_+=A.size;S[D.name]=P}else S[D.name]=A.read(s+_),_+=A.size}return[S,_]}function v(s,r,S){function _(m,D,A){switch(D){case"int8":case"char":return{read:P=>m.getInt8(P),size:1};case"uint8":case"uchar":return{read:P=>m.getUint8(P),size:1};case"int16":case"short":return{read:P=>m.getInt16(P,A),size:2};case"uint16":case"ushort":return{read:P=>m.getUint16(P,A),size:2};case"int32":case"int":return{read:P=>m.getInt32(P,A),size:4};case"uint32":case"uint":return{read:P=>m.getUint32(P,A),size:4};case"float32":case"float":return{read:P=>m.getFloat32(P,A),size:4};case"float64":case"double":return{read:P=>m.getFloat64(P,A),size:8}}}for(let m=0,D=s.length;m<D;m++){const A=s[m];A.type==="list"?(A.countReader=_(r,A.countType,S),A.valueReader=_(r,A.itemType,S)):A.valueReader=_(r,A.type,S)}}function E(s,r){const S=o(),_=r.format==="binary_little_endian",m=new DataView(s,r.headerLength);let D,A=0;for(let P=0;P<r.elements.length;P++){const H=r.elements[P],p=H.properties,u=d(p);v(p,m,_);for(let C=0;C<H.count;C++){D=T(A,p),A+=D[1];const F=D[0];M(S,H.name,F,u)}}return b(S)}function x(s){let r=0,S=!0,_="";const m=[],D=new TextDecoder().decode(s.subarray(0,5)),A=/^ply\r\n/.test(D);do{const P=String.fromCharCode(s[r++]);P!==`
`&&P!=="\r"?_+=P:(_==="end_header"&&(S=!1),_!==""&&(m.push(_),_=""))}while(S&&r<s.length);return A===!0&&r++,{headerText:m.join("\r")+"\r",headerLength:r}}let N;const U=this;if(n instanceof ArrayBuffer){const s=new Uint8Array(n),{headerText:r,headerLength:S}=x(s),_=t(r,S);if(_.format==="ascii"){const m=new TextDecoder().decode(s);N=f(m,_)}else N=E(n,_)}else N=f(n,t(n));return N}}class qd{constructor(n){this.arr=n,this.i=0}empty(){return this.i>=this.arr.length}next(){return this.arr[this.i++]}}export{Kd as L,$d as O,eu as P,jd as W,ha as a,Jd as b,Qd as m};
