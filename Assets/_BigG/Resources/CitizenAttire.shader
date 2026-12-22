// Paints a Citizen's clothes in the colours asked for. Run once per outfit by Wardrobe (CitizenBody.cs), into a texture that the
// ordinary Lit shader then uses. The clothes in _MainTex are grey and average 0.5, so colour x texture x 2 is the colour asked for.
Shader "BigG/Citizen Attire"
{
    Properties
    {
        [NoScaleOffset] _MainTex ("Base colour, clothes in grey", 2D) = "white" {}
        [NoScaleOffset] _Attire ("R jacket, G trousers, B shirt, A tie", 2D) = "black" {}
        _Jacket ("Jacket", Color) = (0.5, 0.5, 0.5, 1)
        _Trousers ("Trousers", Color) = (0.5, 0.5, 0.5, 1)
        _Shirt ("Shirt", Color) = (0.5, 0.5, 0.5, 1)
        _Tie ("Tie", Color) = (0.5, 0.5, 0.5, 1)
    }
    SubShader
    {
        Tags { "RenderPipeline" = "UniversalPipeline" }
        Pass
        {
            Name "Attire"
            Cull Off ZWrite Off ZTest Always
            HLSLPROGRAM
            #pragma vertex Vert
            #pragma fragment Frag
            #include "Packages/com.unity.render-pipelines.universal/ShaderLibrary/Core.hlsl"
            TEXTURE2D(_MainTex); SAMPLER(sampler_MainTex);
            TEXTURE2D(_Attire); SAMPLER(sampler_Attire);
            CBUFFER_START(UnityPerMaterial)
                float4 _Jacket; float4 _Trousers; float4 _Shirt; float4 _Tie;
            CBUFFER_END
            struct Attributes { float4 positionOS : POSITION; float2 uv : TEXCOORD0; };
            struct Varyings { float4 positionCS : SV_POSITION; float2 uv : TEXCOORD0; };
            Varyings Vert(Attributes v)
            {
                Varyings o;
                o.positionCS = TransformObjectToHClip(v.positionOS.xyz);
                o.uv = v.uv;
                return o;
            }
            float4 Frag(Varyings i) : SV_Target
            {
                float3 cloth = SAMPLE_TEXTURE2D_LOD(_MainTex, sampler_MainTex, i.uv, 0).rgb;
                float4 worn = SAMPLE_TEXTURE2D_LOD(_Attire, sampler_Attire, i.uv, 0);
                float3 colour = cloth * (1 - saturate(worn.r + worn.g + worn.b + worn.a));
                colour += cloth * 2 * (worn.r * _Jacket.rgb + worn.g * _Trousers.rgb + worn.b * _Shirt.rgb + worn.a * _Tie.rgb);
                return float4(saturate(colour), 1);
            }
            ENDHLSL
        }
    }
}
