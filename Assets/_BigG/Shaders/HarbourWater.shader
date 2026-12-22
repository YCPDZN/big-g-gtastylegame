// Night water. Samples the mirrored view drawn by HarbourReflection.cs, stretched into long vertical streaks.
Shader "BigG/Harbour Water"
{
    Properties
    {
        [Normal][NoScaleOffset] _NormalMap ("Ripples", 2D) = "bump" {}
        _DeepColor ("Deep colour", Color) = (0.004, 0.008, 0.012, 1)
        _Tiling ("Tiling (per metre): small, large", Vector) = (0.16, 0.045, 0, 0)
        _Speed ("Speed", Float) = 0.035
        _Distort ("Distortion: sideways, vertical", Vector) = (0.012, 0.055, 0, 0)
        _Streak ("Streak length", Range(0, 0.3)) = 0.10
        _Strength ("Reflection strength", Range(0, 2)) = 0.85
    }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" "RenderType" = "Opaque" "Queue" = "Geometry+10" }
        Pass
        {
            Name "Forward"
            Tags { "LightMode" = "UniversalForward" }
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURE2D(_NormalMap); SAMPLER(sampler_NormalMap);
            TEXTURE2D(_BigGReflection); SAMPLER(sampler_linear_clamp);
            CBUFFER_START(UnityPerMaterial)
                float4 _DeepColor; float4 _Tiling; float4 _Distort;
                float _Speed; float _Streak; float _Strength;
            CBUFFER_END
            struct Attributes { float4 positionOS : POSITION; };
            struct Varyings { float4 positionCS : SV_POSITION; float3 positionWS : TEXCOORD0; };
            Varyings Vert(Attributes v)
            {
                Varyings o;
                o.positionWS = TransformObjectToWorld(v.positionOS.xyz);
                o.positionCS = TransformWorldToHClip(o.positionWS);
                return o;
            }
            float2 Ripple(float2 uv) { return UnpackNormal(SAMPLE_TEXTURE2D(_NormalMap, sampler_NormalMap, uv)).xy; }
            half4 Frag(Varyings i) : SV_Target
            {
                float t = _Time.y * _Speed;
                float2 p = i.positionWS.xz;
                float2 n = Ripple(p * _Tiling.x * float2(0.5, 1) + float2(t, t * 0.7)) + Ripple(p * _Tiling.y * float2(0.5, 1) - float2(t * 0.6, -t * 0.4));

                float2 screen = GetNormalizedScreenSpaceUV(i.positionCS);
                // The mirror camera draws the reflection upside down, so flip it back here.
                float2 uv = float2(screen.x, 1.0 - screen.y) + n * _Distort.xy;

                float3 sum = 0; float weight = 0;
                [unroll] for (int k = -5; k <= 5; k++)
                {
                    float f = k / 5.0, w = 1.0 - 0.8 * abs(f);
                    float2 tap = uv + float2(n.x * 0.006 * f, f * _Streak);
                    sum += SAMPLE_TEXTURE2D_LOD(_BigGReflection, sampler_linear_clamp, tap, 0).rgb * w;
                    weight += w;
                }
                float3 view = normalize(_WorldSpaceCameraPos - i.positionWS);
                float fresnel = 0.12 + 0.88 * pow(saturate(1.0 - view.y), 4.0);
                float sparkle = saturate(0.75 + n.y * 1.1);
                return half4(_DeepColor.rgb + (sum / weight) * fresnel * sparkle * _Strength, 1);
            }
            ENDHLSL
        }
        Pass
        {
            Name "DepthOnly"
            Tags { "LightMode" = "DepthOnly" }
            ZWrite On
            ColorMask R
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            CBUFFER_START(UnityPerMaterial)
                float4 _DeepColor; float4 _Tiling; float4 _Distort;
                float _Speed; float _Streak; float _Strength;
            CBUFFER_END
            float4 Vert(float4 positionOS : POSITION) : SV_POSITION { return TransformObjectToHClip(positionOS.xyz); }
            half Frag(float4 positionCS : SV_POSITION) : SV_Target { return positionCS.z; }
            ENDHLSL
        }
    }
}
